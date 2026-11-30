"""Append-only tool invocation records for the local SQLite audit trail."""

import sqlite3
from contextlib import closing
from pathlib import Path

from pydantic import AwareDatetime

from sentinelops.tools.contracts import Contract
from sentinelops.tools.diagnostic_models import Status


class AuditRecord(Contract):
    invocation_id: str
    occurred_at: AwareDatetime
    agent_id: str
    tool: str
    scenario_id: str
    parameters: dict[str, str | int]
    evidence_ids: tuple[str, ...]
    duration_ms: float
    status: Status
    permission: str


class SQLiteToolAudit:
    def __init__(self, database: Path):
        self.database = database
        with closing(sqlite3.connect(self.database)) as connection, connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS tool_invocations (
                    sequence INTEGER PRIMARY KEY,
                    invocation_id TEXT UNIQUE NOT NULL,
                    scenario_id TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    tool TEXT NOT NULL,
                    status TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
            """)

    def append(self, record: AuditRecord) -> None:
        with closing(sqlite3.connect(self.database)) as connection, connection:
            connection.execute(
                """
                INSERT INTO tool_invocations
                    (invocation_id, scenario_id, agent_id, tool, status, payload)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    record.invocation_id,
                    record.scenario_id,
                    record.agent_id,
                    record.tool,
                    record.status,
                    record.model_dump_json(),
                ),
            )
