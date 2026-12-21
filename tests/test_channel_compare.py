"""Tests de comparaison multi-chaines."""

from analytics.channel_compare import build_channel_comparison


def test_build_channel_comparison():
    records = [
        {
            "video_id": "v1",
            "channel_title": "Chaine A",
            "view_count": 1000,
            "confiance": 70,
            "calculated_engagement_rate": 12.5,
        },
        {
            "video_id": "v2",
            "channel_title": "Chaine A",
            "view_count": 500,
            "confiance": 20,
            "calculated_engagement_rate": 8.0,
        },
        {
            "video_id": "v3",
            "channel_title": "Chaine B",
            "view_count": 1200,
            "confiance": 60,
            "calculated_engagement_rate": 15.0,
        },
    ]

    table = build_channel_comparison(records)

    assert len(table) == 2
    row_a = table[table["channel_title"] == "Chaine A"].iloc[0]
    assert row_a["videos_analysees"] == 2
    assert row_a["videos_sponsor_potentiel"] == 1
    assert row_a["taux_sponsor_potentiel"] == 50.0


def test_build_channel_comparison_empty_when_missing_fields():
    records = [{"channel_title": "Chaine A"}]
    table = build_channel_comparison(records)
    assert table.empty

