from sqlalchemy import JSON, BigInteger, Boolean, Column, ForeignKey, Integer, String, Table
from .base import metadata


# 更正重算任务：每个受影响批次在每次更正下产生一条，按登记顺序逐版核验
recomputes = Table(
    "recomputes", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("correction_id", ForeignKey("corrections.id"), nullable=False, index=True),
    Column("correction_seq", Integer, nullable=False, index=True),
    Column("run_id", ForeignKey("runs.id"), nullable=False, index=True),
    Column("status", String(16), nullable=False, index=True),
    Column("affected", Boolean, nullable=False),
    Column("changed_codes", JSON(none_as_null=True), nullable=True),
    Column("result", JSON(none_as_null=True), nullable=True),
    Column("digest", String(64), nullable=True),
    Column("failure", String(320), nullable=True),
    Column("actor", String(48), nullable=False),
    Column("created_at", BigInteger, nullable=False),
    Column("finished_at", BigInteger, nullable=True),
)
