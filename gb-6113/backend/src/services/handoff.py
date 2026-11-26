"""交班判定与更正重算。

规则：
- 回放批次冻结入队时的剧本版本，更正期间照常接单；
- 故障前维护窗有变化的批次先暂停交班，再用最新版重算；
- 答复路径或可恢复凭条变化即撤回交班，原批次与签字留档；
- 存在登记更晚的更正时，旧版核验即使晚完成也不能放行（跳过）。
"""

import logging
from time import time

from sqlalchemy import func, insert, select, update

from src.constants.handoff_state import HandoffState
from src.constants.job_state import JobState
from src.domain import correction as domain
from src.models.corrections import corrections
from src.models.recomputes import recomputes
from src.models.runs import runs
from src.utils.serial import content_digest
from . import audit

logger = logging.getLogger(__name__)


def latest_seq(db):
    return db.execute(select(func.coalesce(func.max(corrections.c.seq), 0))).scalar_one()


def latest_correction(db):
    row = db.execute(select(corrections).order_by(corrections.c.seq.desc()).limit(1)).mappings().first()
    return dict(row) if row else None


def freeze(db, case_payload):
    """新批次入队时冻结剧本版本（深拷贝 JSON 并记录当前更正序号）。"""
    seq = latest_seq(db)
    return dict(case_payload), seq


def plan_wave(db, correction_id, seq, actor):
    """登记更正后为需要核验的已完成批次建立重算任务。"""
    finished = db.execute(select(runs).where(runs.c.status == JobState.DONE)).mappings().all()
    affected_total = 0
    for run in finished:
        # 批次冻结在某个剧本版本上：只有登记更晚的更正才可能影响它
        if (run["snapshot_seq"] or 0) >= seq:
            continue
        affected = domain.maintenance_changed(run["snapshot_payload"], _correction_payload(db, correction_id))
        already_open = run["handoff"] != HandoffState.CLEARED
        if not affected and not already_open:
            continue
        if affected:
            affected_total += 1
            db.execute(update(runs).where(runs.c.id == run["id"]).values(
                handoff=HandoffState.PAUSED,
                handoff_reason=f"更正 #{seq} 改变了故障前维护窗，暂停交班，等待最新剧本重算",
            ))
        # 曾被暂停/撤回的批次即使本版未再改变，也要随最新版重新给出行不行的结论
        db.execute(insert(recomputes).values(
            correction_id=correction_id, correction_seq=seq, run_id=run["id"],
            status=JobState.QUEUED, affected=affected, actor=actor, created_at=int(time()),
        ))
    return affected_total


def _correction_payload(db, correction_id):
    return db.execute(select(corrections.c.payload).where(corrections.c.id == correction_id)).scalar_one()


def settle_finished_run(db, run_row):
    """批次刚完成时：若入队后已有更新的更正版本，直接挂入最新一版重算。"""
    newest = latest_correction(db)
    if newest is None or (run_row["snapshot_seq"] or 0) >= newest["seq"]:
        db.execute(update(runs).where(runs.c.id == run_row["id"]).values(
            handoff=HandoffState.CLEARED, handoff_reason=None,
        ))
        return
    if not domain.maintenance_changed(run_row["snapshot_payload"], newest["payload"]):
        db.execute(update(runs).where(runs.c.id == run_row["id"]).values(
            handoff=HandoffState.CLEARED, handoff_reason=None,
        ))
        return
    seq = newest["seq"]
    db.execute(update(runs).where(runs.c.id == run_row["id"]).values(
        handoff=HandoffState.PAUSED,
        handoff_reason=f"更正 #{seq} 改变了故障前维护窗，暂停交班，等待最新剧本重算",
    ))
    db.execute(insert(recomputes).values(
        correction_id=newest["id"], correction_seq=seq, run_id=run_row["id"],
        status=JobState.QUEUED, affected=True, actor="worker", created_at=int(time()),
    ))


def service_one_recompute():
    """worker 取出一条重算任务并给出交班结论。"""
    from src.config.resources import engine

    with engine.begin() as db:
        statement = (
            select(recomputes).where(recomputes.c.status == JobState.QUEUED)
            .order_by(recomputes.c.id).limit(1).with_for_update(skip_locked=True)
        )
        job = db.execute(statement).mappings().first()
        if job is None:
            return False
        try:
            _process(db, dict(job))
        except Exception as exc:
            raise RecomputeFailure(job["id"], exc) from exc
        return True


def _process(db, job):
    newest_seq = latest_seq(db)
    run = db.execute(select(runs).where(runs.c.id == job["run_id"])).mappings().first()
    if run is None:
        _finish_job(db, job, JobState.FAILED, failure="原批次不存在")
        return

    # 旧版核验晚完成也不能放行：存在登记更晚的更正时直接跳过，结论留给最新版
    if newest_seq > job["correction_seq"]:
        _finish_job(db, job, JobState.SKIPPED,
                    failure=f"更正 #{newest_seq} 已登记，#{job['correction_seq']} 版核验结果不再放行")
        audit.record(db, "recompute_skip", "worker", "recompute", job["id"])
        return

    correction = db.execute(
        select(corrections).where(corrections.c.id == job["correction_id"])
    ).mappings().one()
    try:
        result, changed_codes = domain.recompute(run["result"], correction["payload"], run["parameter"])
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        reason = str(exc) or "更正剧本无法重算"
        _finish_job(db, job, JobState.FAILED, failure=reason[:320])
        db.execute(update(runs).where(runs.c.id == run["id"]).values(
            handoff=HandoffState.PAUSED,
            handoff_reason=f"更正 #{job['correction_seq']} 重算失败：{reason[:240]}",
        ))
        audit.record(db, "recompute_failed", "worker", "recompute", job["id"])
        return

    seq = job["correction_seq"]
    if changed_codes:
        handoff = HandoffState.WITHDRAWN
        reason = (f"更正 #{seq} 重算发现答复路径或可恢复凭条变化（{ '、'.join(changed_codes) }），"
                  "撤回交班，原批次与签字留档")
    else:
        handoff = HandoffState.RENEWED
        reason = f"更正 #{seq} 重算答复路径与可恢复凭条均未变化，可以交班"
    _finish_job(db, job, JobState.DONE, result=result,
                digest=content_digest(result), changed_codes=changed_codes)
    db.execute(update(runs).where(runs.c.id == run["id"]).values(
        handoff=handoff, handoff_reason=reason[:320],
    ))
    audit.record(db, "recompute_done", "worker", "recompute", job["id"])


def _finish_job(db, job, status, result=None, digest=None, changed_codes=None, failure=None):
    db.execute(update(recomputes).where(recomputes.c.id == job["id"]).values(
        status=status, result=result, digest=digest,
        changed_codes=changed_codes, failure=failure, finished_at=int(time()),
    ))


class RecomputeFailure(Exception):
    def __init__(self, job_id, cause):
        super().__init__(str(cause))
        self.job_id = job_id
        self.cause = cause


def fail_recompute(job_failure):
    from src.config.resources import engine

    with engine.begin() as db:
        job_id = job_failure.job_id
        current = db.execute(
            select(recomputes.c.status).where(recomputes.c.id == job_id).with_for_update()
        ).scalar()
        if current != JobState.QUEUED:
            return
        cause = job_failure.cause
        reason = str(cause) or "重算失败，请检查 worker 日志"
        _finish_job(db, {"id": job_id}, JobState.FAILED, failure=reason[:320])
        logger.exception("Recompute %s failed", job_id)
