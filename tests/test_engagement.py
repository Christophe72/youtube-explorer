"""Tests des indicateurs d'engagement calcules."""

from analytics.engagement import compute_engagement_metrics


def test_compute_engagement_metrics_with_views():
    metrics = compute_engagement_metrics(1000, 120, 30)
    assert metrics["calculated_like_rate"] == 12.0
    assert metrics["calculated_comment_rate"] == 3.0
    assert metrics["calculated_engagement_rate"] == 15.0


def test_compute_engagement_metrics_without_views():
    metrics = compute_engagement_metrics(0, 5, 2)
    assert metrics["calculated_like_rate"] is None
    assert metrics["calculated_comment_rate"] is None
    assert metrics["calculated_engagement_rate"] is None

