"""Graphiques Matplotlib complementaires."""

from __future__ import annotations

from typing import Any

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.figure import Figure


def build_monthly_sponsored_figure(filtered_df: pd.DataFrame) -> Figure | None:
    if filtered_df.empty or "published_at" not in filtered_df.columns:
        return None
    by_month = filtered_df.copy()
    published = pd.to_datetime(by_month["published_at"], errors="coerce", utc=True)
    by_month["month"] = published.dt.tz_localize(None).dt.to_period("M").astype(str)
    by_month = by_month[by_month["month"].notna() & (by_month["month"] != "NaT")]
    if by_month.empty:
        return None

    monthly = by_month.groupby("month", as_index=False).size()
    monthly.columns = ["month", "count"]

    fig, ax = plt.subplots(figsize=(8, 3.8))
    ax.plot(monthly["month"], monthly["count"], marker="o")
    ax.set_title("Videos sponsorisees par mois (Matplotlib)")
    ax.set_xlabel("Mois")
    ax.set_ylabel("Videos")
    ax.tick_params(axis="x", rotation=45)
    fig.tight_layout()
    return fig


def build_channel_engagement_figure(channel_compare_records: list[dict[str, Any]]) -> Figure | None:
    if not channel_compare_records:
        return None
    df = pd.DataFrame(channel_compare_records)
    if df.empty or "channel_title" not in df.columns or "engagement_moyen" not in df.columns:
        return None

    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.bar(df["channel_title"], df["engagement_moyen"])
    ax.set_title("Engagement moyen par chaine (Matplotlib)")
    ax.set_xlabel("Chaine")
    ax.set_ylabel("Engagement moyen (%)")
    ax.tick_params(axis="x", rotation=35)
    fig.tight_layout()
    return fig




