"""Classement des sponsors (les plus presents / les plus vus)."""

from __future__ import annotations

from typing import Any

import pandas as pd

# Critere affiche -> colonne de tri du classement.
RANKING_CRITERIA: dict[str, str] = {
    "Nombre de videos": "Videos",
    "Vues totales": "Vues totales",
    "Vues moyennes": "Vues moyennes",
}

RANKING_COLUMNS = ["Rang", "Sponsor", "Videos", "Vues totales", "Vues moyennes", "Chaines", "Confiance moyenne", "Derniere video"]


def build_sponsor_ranking(records: list[dict[str, Any]], criterion: str = "Nombre de videos") -> pd.DataFrame:
    """Une ligne par sponsor, triee selon le critere, avec un rang commencant a 1."""
    rows = []
    for record in records:
        sponsors = record.get("sponsors_potentiels")
        if not isinstance(sponsors, list):
            continue
        for sponsor in {str(s).strip() for s in sponsors if s is not None and str(s).strip()}:
            rows.append(
                {
                    "Sponsor": sponsor,
                    "video_id": record.get("video_id"),
                    "view_count": int(record.get("view_count") or 0),
                    "channel_title": record.get("channel_title"),
                    "confiance": record.get("confiance"),
                    "published_at": record.get("published_at"),
                }
            )
    if not rows:
        return pd.DataFrame(columns=RANKING_COLUMNS)

    df = pd.DataFrame(rows)
    df["published_at"] = pd.to_datetime(df["published_at"], errors="coerce", utc=True)
    ranking = (
        df.groupby("Sponsor")
        .agg(
            **{
                "Videos": ("video_id", "count"),
                "Vues totales": ("view_count", "sum"),
                "Vues moyennes": ("view_count", "mean"),
                "Chaines": ("channel_title", "nunique"),
                "Confiance moyenne": ("confiance", "mean"),
                "Derniere video": ("published_at", "max"),
            }
        )
        .reset_index()
    )
    ranking["Vues moyennes"] = ranking["Vues moyennes"].round(0).astype(int)
    ranking["Confiance moyenne"] = ranking["Confiance moyenne"].round(1)
    ranking["Derniere video"] = ranking["Derniere video"].dt.date

    sort_column = RANKING_CRITERIA.get(criterion, "Videos")
    secondary = "Vues totales" if sort_column != "Vues totales" else "Videos"
    ranking = ranking.sort_values([sort_column, secondary, "Sponsor"], ascending=[False, False, True]).reset_index(drop=True)
    ranking.insert(0, "Rang", range(1, len(ranking) + 1))
    return ranking[RANKING_COLUMNS]


def top_sponsors(records: list[dict[str, Any]], count: int, criterion: str = "Nombre de videos") -> list[str]:
    """Noms des `count` plus gros sponsors selon le critere."""
    ranking = build_sponsor_ranking(records, criterion)
    return ranking["Sponsor"].head(max(count, 0)).tolist()
