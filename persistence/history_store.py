"""Historique SQLite des analyses YouTube Explorer."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class HistoryStore:
    """Stockage minimal et conforme de l'historique des recherches."""

    def __init__(self, db_path: str | Path = "data/history.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS search_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    searched_at TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    source_value TEXT,
                    analyzed_count INTEGER NOT NULL,
                    sponsored_count INTEGER NOT NULL,
                    total_views INTEGER NOT NULL,
                    avg_engagement REAL,
                    quota_estimate INTEGER NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_search_history_date ON search_history(searched_at DESC)"
            )

    def add_entry(
        self,
        *,
        source_type: str,
        source_value: str,
        analyzed_count: int,
        sponsored_count: int,
        total_views: int,
        avg_engagement: float | None,
        quota_estimate: int,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO search_history (
                    searched_at,
                    source_type,
                    source_value,
                    analyzed_count,
                    sponsored_count,
                    total_views,
                    avg_engagement,
                    quota_estimate
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    datetime.now(timezone.utc).isoformat(),
                    source_type,
                    source_value,
                    int(analyzed_count),
                    int(sponsored_count),
                    int(total_views),
                    float(avg_engagement) if avg_engagement is not None else None,
                    int(quota_estimate),
                ),
            )

    def list_recent(self, limit: int = 20) -> list[dict[str, Any]]:
        safe_limit = max(1, min(int(limit), 200))
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, searched_at, source_type, source_value, analyzed_count,
                       sponsored_count, total_views, avg_engagement, quota_estimate
                FROM search_history
                ORDER BY searched_at DESC
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()
        return [
            {
                "id": row[0],
                "searched_at": row[1],
                "source_type": row[2],
                "source_value": row[3],
                "analyzed_count": row[4],
                "sponsored_count": row[5],
                "total_views": row[6],
                "avg_engagement": row[7],
                "quota_estimate": row[8],
            }
            for row in rows
        ]

