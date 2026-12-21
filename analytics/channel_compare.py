"""Comparaison de performances entre plusieurs chaines YouTube."""

from __future__ import annotations

from typing import Any

import pandas as pd


def build_channel_comparison(records: list[dict[str, Any]]) -> pd.DataFrame:
    """Construire un tableau comparatif par chaine.

    Retourne un DataFrame vide si les champs minimaux sont absents.
    """
    if not records:
        return pd.DataFrame()

    df = pd.DataFrame(records)
    required = {"channel_title", "view_count", "confiance", "calculated_engagement_rate"}
    if not required.issubset(set(df.columns)):
        return pd.DataFrame()

    if "video_id" not in df.columns:
        df["video_id"] = None

    grouped = df.groupby("channel_title", dropna=True)
    summary = grouped.agg(
        videos_analysees=("video_id", "count"),
        vues_totales=("view_count", "sum"),
        engagement_moyen=("calculated_engagement_rate", "mean"),
        confiance_moyenne=("confiance", "mean"),
    ).reset_index()

    sponsored = grouped["confiance"].apply(lambda s: int((s >= 50).sum())).reset_index(name="videos_sponsor_potentiel")
    summary = summary.merge(sponsored, on="channel_title", how="left")

    summary["taux_sponsor_potentiel"] = summary.apply(
        lambda row: round((row["videos_sponsor_potentiel"] / row["videos_analysees"] * 100), 2)
        if row["videos_analysees"]
        else 0.0,
        axis=1,
    )

    summary["engagement_moyen"] = summary["engagement_moyen"].round(4)
    summary["confiance_moyenne"] = summary["confiance_moyenne"].round(2)
    return summary.sort_values(["engagement_moyen", "vues_totales"], ascending=[False, False], kind="stable")


