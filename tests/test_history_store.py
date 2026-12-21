"""Tests du stockage SQLite d'historique."""

from pathlib import Path

from persistence.history_store import HistoryStore


def test_history_store_add_and_list(tmp_path: Path):
    store = HistoryStore(tmp_path / "history.db")
    store.add_entry(
        source_type="url",
        source_value="https://www.youtube.com/watch?v=abc",
        analyzed_count=3,
        sponsored_count=1,
        total_views=1500,
        avg_engagement=4.2,
        quota_estimate=12,
    )

    rows = store.list_recent(limit=5)
    assert len(rows) == 1
    assert rows[0]["source_type"] == "url"
    assert rows[0]["analyzed_count"] == 3
    assert rows[0]["quota_estimate"] == 12

