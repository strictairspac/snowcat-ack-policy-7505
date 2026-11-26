from sqlalchemy import JSON, BigInteger, Column, ForeignKey, Integer, String, Table
from .base import metadata
from ..constants.handoff_state import HandoffState


runs = Table(
    "runs", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("case_id", ForeignKey("cases.id"), nullable=False, index=True),
    Column("status", String(16), nullable=False, index=True),
    Column("parameter", Integer, nullable=False),
    Column("actor", String(48), nullable=False),
    Column("created_at", BigInteger, nullable=False),
    Column("finished_at", BigInteger, nullable=True),
    Column("result", JSON(none_as_null=True), nullable=True),
    Column("failure", String(320), nullable=True),
    Column("digest", String(64), nullable=True),
    # 入队时冻结的剧本版本：回放始终按该版本执行，更正期间照常接单
    Column("snapshot_payload", JSON(none_as_null=True), nullable=True),
    Column("snapshot_seq", Integer, nullable=True),
    # 交班状态与原因
    Column("handoff", String(16), nullable=False, server_default=HandoffState.CLEARED, index=True),
    Column("handoff_reason", String(320), nullable=True),
)
