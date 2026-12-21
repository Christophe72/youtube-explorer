"""Calcul d'indicateurs d'engagement derives des statistiques YouTube."""

from __future__ import annotations

from typing import Any


def _to_int(value: Any) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return 0
    return max(parsed, 0)


def compute_engagement_metrics(view_count: Any, like_count: Any, comment_count: Any) -> dict[str, float | int | None]:
    """Retourner des ratios d'engagement en pourcentage.

    - taux_j_aime = likes / vues * 100
    - taux_commentaires = commentaires / vues * 100
    - taux_engagement = (likes + commentaires) / vues * 100
    """
    views = _to_int(view_count)
    likes = _to_int(like_count)
    comments = _to_int(comment_count)

    if views <= 0:
        return {
            "calculated_view_count": views,
            "calculated_like_count": likes,
            "calculated_comment_count": comments,
            "calculated_like_rate": None,
            "calculated_comment_rate": None,
            "calculated_engagement_rate": None,
        }

    like_rate = round((likes / views) * 100, 4)
    comment_rate = round((comments / views) * 100, 4)
    engagement_rate = round(((likes + comments) / views) * 100, 4)

    return {
        "calculated_view_count": views,
        "calculated_like_count": likes,
        "calculated_comment_count": comments,
        "calculated_like_rate": like_rate,
        "calculated_comment_rate": comment_rate,
        "calculated_engagement_rate": engagement_rate,
    }

