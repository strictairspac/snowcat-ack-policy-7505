import time

from fastapi import HTTPException
from redis.exceptions import RedisError
from sqlalchemy.exc import IntegrityError
from src.config.resources import cache, engine
from src.services import cases, corrections, runs, reviews
from src.services import recompute_records


def new_case(data, user):
    with engine.begin() as db:
        return cases.create(db, data, user["username"])


def new_run(case_id, data, user):
    with engine.begin() as db:
        run = runs.enqueue(db, case_id, data.parameter, user["username"])
    _wake(run["id"])
    return run


def new_review(run_id, data, user):
    with engine.begin() as db:
        return reviews.sign(db, run_id, data, user["username"])


def new_correction(data, user):
    # 两份更正同时提交时以登记顺序为准：PG 用咨询锁串行；其他方言靠 seq 唯一约束
    # 冲突后整事务重试，保证序号连续、先提交者版本号更小。
    entry = None
    for attempt in range(6):
        try:
            with engine.begin() as db:
                entry = corrections.register(db, data, user["username"])
            break
        except IntegrityError:
            entry = None
            if engine.dialect.name != "postgresql":
                time.sleep(0.02 * (attempt + 1))
    if entry is None:
        raise HTTPException(503, "更正登记并发冲突，请稍后重试")
    _wake(entry["id"])
    return entry


def recompute_history(run_id=None, correction_id=None):
    with engine.connect() as db:
        return recompute_records.list_recomputes(db, run_id, correction_id)


def _wake(identifier):
    try:
        cache.lpush("workbench:wake", str(identifier))
        cache.ltrim("workbench:wake", 0, 99)
    except RedisError:
        # The database holds the durable queue. The worker also polls it.
        pass
