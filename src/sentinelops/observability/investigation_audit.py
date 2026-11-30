"""Ordered investigation events recorded alongside gateway tool audits."""

import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path


class InvestigationAudit:
    def __init__(self, database: Path):
        self.database = database
        with closing(sqlite3.connect(self.database)) as connection, connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS investigation_events (
                    sequence INTEGER PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    occurred_at TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    event TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS investigation_events_run
                ON investigation_events(run_id, sequence)
            """)

    def record(self, run_id: str, stage: str, event: str, payload: dict) -> None:
        with closing(sqlite3.connect(self.database)) as connection, connection:
            connection.execute(
                """
                INSERT INTO investigation_events (run_id, occurred_at, stage, event, payload)
                VALUES (?, ?, ?, ?, ?)
            """,
                (run_id, datetime.now(UTC).isoformat(), stage, event, json.dumps(payload)),
            )

    def timeline(self, run_id: str) -> list[dict]:
        with closing(sqlite3.connect(self.database)) as connection:
            rows = connection.execute(
                """
                SELECT occurred_at, stage, event, payload FROM investigation_events
                WHERE run_id = ? ORDER BY sequence
            """,
                (run_id,),
            ).fetchall()
        return [
            {"occurred_at": at, "stage": stage, "event": event, "payload": json.loads(data)}
            for at, stage, event, data in rows
        ]
