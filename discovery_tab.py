"""Onglet Streamlit "Decouverte sponsors" : quels sponsors participent le plus a YouTube ?

On echantillonne des videos via la recherche YouTube (theme, langue, region, periode),
on detecte les sponsors dans leurs descriptions, puis on calcule pour chaque sponsor
son taux de participation (part des videos et des chaines de l'echantillon qui l'affichent).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

from analytics.sponsor_participation import PARTICIPATION_CRITERIA, build_participation_table
from services.sponsor_detector import SponsorDetector
from services.youtube_service import YouTubeService
from web_tabs import FAILED, _call_service

PAGE_SIZE = 50
QUOTA_PER_PAGE = 101  # search.list (100) + videos.list pour 50 videos (1)
SPONSOR_QUERY = "sponsor|sponsorise|sponsored|partenariat"
PERIODS = {"7 derniers jours": 7, "30 derniers jours": 30, "90 derniers jours": 90, "12 derniers mois": 365, "Tout": None}
ORDERS = {"Pertinence": "relevance", "Plus vues": "viewCount", "Plus recentes": "date"}


def build_query(theme: str, target_sponsored: bool) -> str:
    theme = theme.strip()
    if target_sponsored:
        return f"{theme} {SPONSOR_QUERY}".strip()
    return theme


def collect_sample(service: YouTubeService, query: str, pages: int, filters: dict[str, Any]) -> list[dict[str, Any]]:
    """Recuperer jusqu'a `pages` pages de 50 videos detaillees, sans doublons."""
    seen: dict[str, dict[str, Any]] = {}
    token: str | None = None
    for _ in range(pages):
        rows, token, _ = service.search_videos_advanced_page(query, max_results=PAGE_SIZE, page_token=token, filters=filters)
        for row in rows:
            if row.get("id") and row["id"] not in seen:
                seen[row["id"]] = row
        if not token:
            break
    return list(seen.values())


def detect_sponsors(videos: list[dict[str, Any]], detector: SponsorDetector) -> list[dict[str, Any]]:
    records = []
    for video in videos:
        detection = detector.analyze_description(
            str(video.get("description") or ""),
            declared_paid_promotion=video.get("product_placement_declared"),
        )
        records.append(
            {
                "video_id": video.get("id"),
                "title": video.get("title"),
                "url": video.get("url"),
                "channel_id": video.get("channelId"),
                "channel_title": video.get("channelTitle"),
                "published_at": video.get("publishedAt"),
                "view_count": video.get("viewCount"),
                "sponsors_potentiels": detection["sponsors_potentiels"],
                "confiance": detection["confiance"],
                "verdict": detection["verdict"],
            }
        )
    return records


def render_discovery_tab(plot_template: str = "plotly_white") -> None:
    st.subheader("Decouverte des sponsors par taux de participation")
    st.caption(
        "Echantillonne des videos YouTube, detecte leurs sponsors et mesure la part des videos et des chaines "
        "ou chaque sponsor apparait. Seules les marques connues (data/sponsors.json) sont reconnues."
    )

    with st.form("discovery_form"):
        c1, c2, c3 = st.columns([3, 1, 1])
        theme = c1.text_input("Theme", placeholder="ex: tech, gaming, cuisine, finance")
        language = c2.text_input("Langue", value="fr", help="Code langue : fr, en, es...")
        region = c3.text_input("Region", value="FR", help="Code pays : FR, BE, US...")
        c4, c5, c6 = st.columns(3)
        period = c4.selectbox("Periode", list(PERIODS), index=1)
        order = c5.selectbox("Videos a privilegier", list(ORDERS), index=0)
        pages = c6.slider("Taille de l'echantillon (videos)", min_value=PAGE_SIZE, max_value=500, value=100, step=PAGE_SIZE)
        target_sponsored = st.checkbox(
            "Cibler les videos qui parlent de sponsor",
            value=True,
            help="Ajoute 'sponsor | sponsorise | sponsored | partenariat' a la recherche : plus de sponsors trouves, "
            "mais les taux portent alors sur des videos deja orientees sponsoring.",
        )
        page_count = pages // PAGE_SIZE
        st.caption(f"Cout estime : ~{page_count * QUOTA_PER_PAGE} unites de quota (sur 10 000 par jour).")
        submitted = st.form_submit_button("Trouver les sponsors")

    if submitted:
        query = build_query(theme, target_sponsored)
        if not query:
            st.warning("Indiquez un theme ou cochez le ciblage des videos sponsorisees.")
        else:
            days = PERIODS[period]
            filters: dict[str, Any] = {
                "relevance_language": language.strip(),
                "region_code": region.strip().upper(),
                "order": ORDERS[order],
            }
            if days:
                filters["published_after"] = (date.today() - timedelta(days=days)).isoformat()
            videos = _call_service(
                lambda service: collect_sample(service, query, page_count, filters),
                f"Recherche de {pages} videos...",
            )
            if videos is not FAILED:
                st.session_state.discovery_records = detect_sponsors(videos, SponsorDetector())
                st.session_state.discovery_params = {"query": query, "period": period, "region": filters["region_code"]}

    records: list[dict[str, Any]] = st.session_state.get("discovery_records") or []
    if not records:
        st.info("Lancez une recherche pour voir les sponsors les plus presents.")
        return

    params = st.session_state.get("discovery_params", {})
    channels = len({r.get("channel_id") or r.get("channel_title") for r in records})
    m1, m2, m3 = st.columns(3)
    m1.metric("Videos analysees", len(records))
    m2.metric("Chaines differentes", channels)
    m3.metric("Videos avec sponsor (confiance >= 50)", sum(1 for r in records if int(r.get("confiance") or 0) >= 50))
    st.caption(f"Recherche : \"{params.get('query', '')}\" - {params.get('period', '')} - region {params.get('region', '')}")

    f1, f2, f3 = st.columns(3)
    criterion = f1.selectbox("Classer par", list(PARTICIPATION_CRITERIA), index=0, key="discovery_criterion")
    min_confidence = f2.slider("Confiance min de detection", 0, 100, 50, key="discovery_conf")
    min_channels = f3.number_input("Present sur au moins N chaines", min_value=1, max_value=100, value=1, key="discovery_min_ch")

    table = build_participation_table(records, min_confidence=min_confidence, min_channels=int(min_channels), criterion=criterion)
    if table.empty:
        st.warning("Aucun sponsor ne correspond. Baissez la confiance minimale ou elargissez l'echantillon.")
        return

    st.dataframe(table, width="stretch", hide_index=True)
    sort_column = PARTICIPATION_CRITERIA[criterion]
    top = table.head(20).iloc[::-1]
    fig = px.bar(
        top,
        x=sort_column,
        y="Sponsor",
        orientation="h",
        hover_data=["Videos", "Chaines", "Vues totales"],
        title=f"Top 20 des sponsors - {criterion.lower()}",
        template=plot_template,
    )
    st.plotly_chart(fig, width="stretch")

    now = datetime.now().strftime("%Y%m%d_%H%M%S")
    d1, d2 = st.columns(2)
    d1.download_button(
        "Telecharger le classement (CSV)",
        table.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig"),
        file_name=f"participation_sponsors_{now}.csv",
        mime="text/csv",
    )

    with st.expander("Voir les videos d'un sponsor"):
        chosen = st.selectbox("Sponsor", table["Sponsor"].tolist(), key="discovery_sponsor")
        videos = [
            r for r in records
            if chosen in (r.get("sponsors_potentiels") or []) and int(r.get("confiance") or 0) >= min_confidence
        ]
        detail = pd.DataFrame(videos)[["title", "channel_title", "published_at", "view_count", "confiance", "url"]]
        detail.columns = ["Titre", "Chaine", "Publication", "Vues", "Confiance", "URL"]
        st.dataframe(detail, width="stretch", hide_index=True, column_config={"URL": st.column_config.LinkColumn("URL")})
    d2.download_button(
        "Telecharger les videos analysees (CSV)",
        pd.DataFrame(records).assign(sponsors_potentiels=lambda d: d["sponsors_potentiels"].apply(lambda v: " | ".join(v or [])))
        .to_csv(index=False, encoding="utf-8-sig")
        .encode("utf-8-sig"),
        file_name=f"echantillon_videos_{now}.csv",
        mime="text/csv",
    )
