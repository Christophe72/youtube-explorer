"""Taux de participation des sponsors sur un echantillon de videos YouTube.

Pour chaque sponsor detecte :
- taux de participation videos  = videos ou il apparait / videos analysees ;
- taux de participation chaines = chaines qui l'ont eu au moins une fois / chaines analysees.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

PARTICIPATION_CRITERIA: dict[str, str] = {
    "Taux de participation (videos)": "Taux videos (%)",
    "Taux de participation (chaines)": "Taux chaines (%)",
    "Vues totales": "Vues totales",
}

PARTICIPATION_COLUMNS = [
    "Rang",
    "Sponsor",
    "Videos",
    "Taux videos (%)",
    "Chaines",
    "Taux chaines (%)",
    "Vues totales",
    "Vues moyennes",
    "Confiance moyenne",
]


def _channel_key(record: dict[str, Any]) -> str | None:
    value = record.get("channel_id") or record.get("channel_title")
    return str(value) if value else None


def build_participation_table(
    records: list[dict[str, Any]],
    *,
    min_confidence: int = 0,
    min_channels: int = 1,
    criterion: str = "Taux de participation (videos)",
) -> pd.DataFrame:
    """Classement des sponsors par taux de participation sur l'echantillon `records`.

    Les denominateurs (videos et chaines analysees) portent sur tout l'echantillon ;
    `min_confidence` ne retient que les detections suffisamment fiables.
    """
    total_videos = len(records)
    total_channels = len({key for key in (_channel_key(r) for r in records) if key})
    rows = []
    for record in records:
        if int(record.get("confiance") or 0) < min_confidence:
            continue
        sponsors = record.get("sponsors_potentiels")
        if not isinstance(sponsors, list):
            continue
        for sponsor in {str(s).strip() for s in sponsors if s is not None and str(s).strip()}:
            rows.append(
                {
                    "Sponsor": sponsor,
                    "video_id": record.get("video_id"),
                    "channel": _channel_key(record),
                    "view_count": int(record.get("view_count") or 0),
                    "confiance": int(record.get("confiance") or 0),
                }
            )
    if not rows or not total_videos:
        return pd.DataFrame(columns=PARTICIPATION_COLUMNS)

    df = pd.DataFrame(rows)
    table = (
        df.groupby("Sponsor")
        .agg(
            Videos=("video_id", "nunique"),
            Chaines=("channel", "nunique"),
            **{"Vues totales": ("view_count", "sum"), "Vues moyennes": ("view_count", "mean"), "Confiance moyenne": ("confiance", "mean")},
        )
        .reset_index()
    )
    table["Taux videos (%)"] = (table["Videos"] / total_videos * 100).round(2)
    table["Taux chaines (%)"] = (table["Chaines"] / total_channels * 100).round(2) if total_channels else 0.0
    table["Vues moyennes"] = table["Vues moyennes"].round(0).astype(int)
    table["Confiance moyenne"] = table["Confiance moyenne"].round(1)
    table = table[table["Chaines"] >= min_channels]

    sort_column = PARTICIPATION_CRITERIA.get(criterion, "Taux videos (%)")
    table = table.sort_values([sort_column, "Chaines", "Vues totales", "Sponsor"], ascending=[False, False, False, True])
    table = table.reset_index(drop=True)
    table.insert(0, "Rang", range(1, len(table) + 1))
    return table[PARTICIPATION_COLUMNS]
