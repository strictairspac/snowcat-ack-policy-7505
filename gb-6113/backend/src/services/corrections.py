from time import time

from fastapi import HTTPException
from sqlalchemy import func, insert, select, text, update

from src.config.resources import engine
from src.domain import scenario
from src.models.corrections import corrections
from . import audit, handoff


def list_entries(db):
    return [dict(row) for row in db.execute(
        select(corrections).order_by(corrections.c.seq.asc()).limit(100)
    ).mappings()]


def get(db, correction_id):
    row = db.execute(select(corrections).where(corrections.c.id == correction_id)).mappings().first()
    if row is None:
        raise HTTPException(404, "剧本更正不存在")
    return dict(row)


def latest(db):
    row = db.execute(select(corrections).order_by(corrections.c.seq.desc()).limit(1)).mappings().first()
    return dict(row) if row else None


def _next_seq(db):
    # 两份更正同时提交时以登记顺序为准：PostgreSQL 用事务级咨询锁串行化登记，
    # 其他方言退化为 max+1，并由 seq 唯一约束兜底冲突。
    if engine.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(6113)"))
    return db.execute(select(func.coalesce(func.max(corrections.c.seq), 0))).scalar_one() + 1


def register(db, data, actor):
    """登记一份维护窗更正，并暂停所有故障前维护窗受影响的已完成批次。"""
    try:
        scenario.validate(data.payload)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    seq = _next_seq(db)
    change = db.execute(insert(corrections).values(
        seq=seq, title=data.title, reason=data.reason,
        payload=data.payload, affected_runs=0, actor=actor, created_at=int(time()),
    ))
    correction_id = change.inserted_primary_key[0]

    # 故障前维护窗有变化的批次先暂停交班，再排队用最新版重算
    affected_total = handoff.plan_wave(db, correction_id, seq, actor)
    db.execute(update(corrections).where(corrections.c.id == correction_id).values(
        affected_runs=affected_total))

    audit.record(db, "correction", actor, "correction", correction_id)
    return get(db, correction_id)
