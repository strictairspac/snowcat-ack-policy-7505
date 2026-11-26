from sqlalchemy import inspect, text

from src.models import audit, cases, corrections, recomputes, reviews, runs, users  # Register the tables.
from src.models.base import metadata
from src.models.corrections import corrections as corrections_table
from src.models.recomputes import recomputes as recomputes_table


# v001 已声明 runs 的新列，全新库由 metadata.create_all 直接建出；
# 对已有库，这里按列名幂等补列，并补建更正、重算两张新表。
RUN_COLUMNS = {
    "snapshot_payload": "JSON NULL",
    "snapshot_seq": "INTEGER NULL",
    "handoff": "VARCHAR(16) NOT NULL DEFAULT 'cleared'",
    "handoff_reason": "VARCHAR(320) NULL",
}


def _add_run_columns(connection, dialect):
    existing = {column["name"] for column in inspect(connection).get_columns("runs")}
    payload_type = "JSONB" if dialect == "postgresql" else "JSON"
    for name, ddl in RUN_COLUMNS.items():
        if name in existing:
            continue
        if name == "snapshot_payload":
            ddl = f"{payload_type} NULL"
        connection.execute(text(f"ALTER TABLE runs ADD COLUMN {name} {ddl}"))


def upgrade(connection):
    dialect = connection.dialect.name
    _add_run_columns(connection, dialect)
    metadata.create_all(connection, tables=[corrections_table, recomputes_table])
    # 早期建表若缺少 affected_runs 列，这里幂等补齐
    correction_columns = {column["name"] for column in inspect(connection).get_columns("corrections")}
    if "affected_runs" not in correction_columns:
        connection.execute(text(
            "ALTER TABLE corrections ADD COLUMN affected_runs INTEGER NOT NULL DEFAULT 0"))
