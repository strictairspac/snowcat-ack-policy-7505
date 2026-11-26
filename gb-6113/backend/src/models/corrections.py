from sqlalchemy import JSON, BigInteger, Column, Integer, String, Table
from .base import metadata


# 维护剧本更正登记：seq 为登记顺序，两份更正同时提交时以 seq 为准
corrections = Table(
    "corrections", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("seq", Integer, nullable=False, unique=True),
    Column("title", String(120), nullable=False),
    Column("reason", String(420), nullable=False),
    Column("payload", JSON, nullable=False),
    Column("affected_runs", Integer, nullable=False, server_default="0"),
    Column("actor", String(48), nullable=False),
    Column("created_at", BigInteger, nullable=False),
)
