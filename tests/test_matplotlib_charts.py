"""Tests des graphiques Matplotlib."""

import pandas as pd

from visualization.matplotlib_charts import (
    build_channel_engagement_figure,
    build_monthly_sponsored_figure,
)


def test_build_monthly_sponsored_figure():
    df = pd.DataFrame(
        [
            {"published_at": "2026-01-05T00:00:00Z"},
            {"published_at": "2026-01-20T00:00:00Z"},
            {"published_at": "2026-02-01T00:00:00Z"},
        ]
    )
    fig = build_monthly_sponsored_figure(df)
    assert fig is not None


def test_build_channel_engagement_figure():
    rows = [
        {"channel_title": "A", "engagement_moyen": 3.2},
        {"channel_title": "B", "engagement_moyen": 7.1},
    ]
    fig = build_channel_engagement_figure(rows)
    assert fig is not None

