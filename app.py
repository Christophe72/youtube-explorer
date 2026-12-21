"""Application Streamlit d'analyse des sponsors YouTube."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from io import BytesIO
from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

from analytics.channel_compare import build_channel_comparison
from analytics.engagement import compute_engagement_metrics
from analytics.sponsor_ranking import RANKING_CRITERIA, build_sponsor_ranking, top_sponsors
from config import get_api_key
from discovery_tab import render_discovery_tab
from persistence.history_store import HistoryStore
from services.sponsor_detector import SponsorDetector
from services.sponsorblock_api import SponsorBlockAPI, SponsorBlockError
from services.youtube_api import YouTubeAPI, YouTubeAPIError
from utils.content_filter import CONTENT_FIELDS, matches_content, parse_terms
from utils.duration_parser import iso8601_to_seconds
from utils.url_parser import URLParseError, parse_video_ids_input, parse_youtube_url
from visualization.matplotlib_charts import build_channel_engagement_figure, build_monthly_sponsored_figure
from web_tabs import render_channel_analysis_tab, render_comments_tab, render_search_tab, render_video_channel_tab


def _build_clients() -> tuple[YouTubeAPI, SponsorDetector, SponsorBlockAPI]:
    api_key = get_api_key()
    if not api_key:
        raise YouTubeAPIError("Cle API absente : renseignez YOUTUBE_API_KEY dans .env.")
    return YouTubeAPI(api_key), SponsorDetector(), SponsorBlockAPI()


def _extract_video_list(api: YouTubeAPI, url: str, limit: int, mixed_choice: str) -> list[dict[str, Any]]:
    parsed = parse_youtube_url(url)
    if parsed.resource_type == "mixed":
        if mixed_choice == "video" and parsed.video_id:
            video = api.get_video_details(parsed.video_id)
            return [video] if video else []
        if mixed_choice == "playlist" and parsed.playlist_id:
            return api.get_playlist_videos(parsed.playlist_id, max_videos=limit)
        raise URLParseError("Choix d'analyse invalide pour cette URL mixte.")

    if parsed.resource_type == "video" and parsed.video_id:
        video = api.get_video_details(parsed.video_id)
        return [video] if video else []

    if parsed.resource_type == "playlist" and parsed.playlist_id:
        return api.get_playlist_videos(parsed.playlist_id, max_videos=limit)

    if parsed.resource_type == "channel" and parsed.channel_identifier:
        return api.get_channel_videos(parsed.channel_identifier, max_videos=limit)

    raise URLParseError("Type de ressource non pris en charge.")


def _to_dataframe(records: list[dict[str, Any]]) -> pd.DataFrame:
    if not records:
        return pd.DataFrame()
    df = pd.DataFrame(records)
    if "published_at" in df.columns:
        df["published_at"] = pd.to_datetime(df["published_at"], errors="coerce", utc=True)
        df["published_date"] = df["published_at"].dt.date
    else:
        df["published_date"] = None
    if "view_count" in df.columns:
        df["view_count"] = pd.to_numeric(df["view_count"], errors="coerce").fillna(0).astype(int)
    else:
        df["view_count"] = 0
    return df


def _download_excel_bytes(dataframe: pd.DataFrame) -> bytes:
    output = BytesIO()
    # Excel ne gere pas les dates avec fuseau horaire : on les convertit en UTC naif.
    excel_df = dataframe.copy()
    for column in excel_df.select_dtypes(include=["datetimetz"]).columns:
        excel_df[column] = excel_df[column].dt.tz_convert("UTC").dt.tz_localize(None)
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        excel_df.to_excel(writer, index=False)
    return output.getvalue()


def _download_json_bytes(records: list[dict[str, Any]]) -> bytes:
    return json.dumps(records, ensure_ascii=False, indent=2, default=str).encode("utf-8")


def _flatten_sponsors(value: Any) -> str:
    if isinstance(value, list):
        return " | ".join(str(v) for v in value)
    return str(value) if value is not None else ""


def _as_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    return []


def main() -> None:
    st.set_page_config(page_title="YouTube Sponsor Finder", page_icon="📺", layout="wide")
    st.title("YouTube Sponsor Finder")
    st.caption("Analyse de sponsors, recherche avancee, commentaires et analyse de chaines YouTube.")

    mode_affichage = st.sidebar.radio("Mode visuel", ["Clair", "Sombre"], index=0)
    plot_template = "plotly_dark" if mode_affichage == "Sombre" else "plotly"

    st.sidebar.caption("Options de l'onglet Sponsors")
    limit = st.sidebar.slider("Limite de videos a analyser", min_value=1, max_value=500, value=100, step=1)
    auto_save_step = st.sidebar.selectbox("Sauvegarde progressive", options=[0, 25, 50, 100], index=1)
    history_store = HistoryStore()

    with st.sidebar.expander("Historique recent", expanded=False):
        recent_items = history_store.list_recent(limit=10)
        if not recent_items:
            st.caption("Aucune recherche enregistree.")
        else:
            recent_df = pd.DataFrame(recent_items)
            st.dataframe(recent_df[["searched_at", "source_type", "analyzed_count", "sponsored_count", "quota_estimate"]], hide_index=True)

    tab_sponsors, tab_discovery, tab_search, tab_video, tab_comments, tab_channel = st.tabs(
        ["Sponsors", "Decouverte sponsors", "Recherche avancee", "Video / Chaine", "Commentaires", "Analyse chaine"]
    )
    with tab_sponsors:
        _render_sponsors_tab(plot_template, limit, auto_save_step, history_store)
    with tab_discovery:
        render_discovery_tab(plot_template)
    with tab_search:
        render_search_tab()
    with tab_video:
        render_video_channel_tab()
    with tab_comments:
        render_comments_tab()
    with tab_channel:
        render_channel_analysis_tab()


def _render_sponsors_tab(plot_template: str, limit: int, auto_save_step: int, history_store: HistoryStore) -> None:
    st.subheader("Source des videos")
    url_input = st.text_input(
        "URL YouTube",
        placeholder="https://www.youtube.com/watch?v=... | .../playlist?list=... | .../@NomChaine",
    )
    ids_input = st.text_area("Ou liste d'identifiants videos (separes par espace, virgule ou retour ligne)")

    mixed_choice = "video"
    if url_input.strip():
        try:
            parsed_preview = parse_youtube_url(url_input.strip())
            if parsed_preview.resource_type == "mixed":
                mixed_choice = st.radio(
                    "Cette URL contient une video ET une playlist. Que voulez-vous analyser ?",
                    options=["video", "playlist"],
                    horizontal=True,
                )
        except URLParseError:
            pass

    launch = st.button("Analyser", type="primary")

    if "analysis_records" not in st.session_state:
        st.session_state.analysis_records = []
    if "last_quota_estimate" not in st.session_state:
        st.session_state.last_quota_estimate = 0

    if launch:
        try:
            youtube_api, detector, sponsorblock = _build_clients()
        except YouTubeAPIError as error:
            st.error(str(error))
            return

        source_type = "unknown"
        source_value = ""
        try:
            if ids_input.strip():
                video_ids = parse_video_ids_input(ids_input)
                videos = youtube_api.get_multiple_video_details(video_ids[:limit])
                source_type = "video_ids"
                source_value = f"{len(video_ids)} id(s)"
            elif url_input.strip():
                videos = _extract_video_list(youtube_api, url_input.strip(), limit, mixed_choice)
                source_type = "url"
                source_value = url_input.strip()
            else:
                st.error("Veuillez fournir une URL ou une liste d'identifiants de videos.")
                return
        except (URLParseError, YouTubeAPIError, ValueError) as error:
            st.error(str(error))
            return

        if not videos:
            st.warning("Aucune video analysee.")
            return

        progress = st.progress(0.0)
        status = st.empty()
        records: list[dict[str, Any]] = []

        for index, video in enumerate(videos, start=1):
            status.text(f"Analyse {index}/{len(videos)} : {video.get('title') or 'Titre indisponible'}")
            sponsorblock_data = {"segments": [], "segment_count": 0, "total_duration": 0.0}
            video_id = video.get("video_id")
            if isinstance(video_id, str) and video_id:
                try:
                    sponsorblock_data = sponsorblock.get_sponsor_segments(video_id)
                except SponsorBlockError:
                    # Les erreurs SponsorBlock ne doivent pas bloquer l'analyse globale.
                    sponsorblock_data = {
                        "segments": [],
                        "segment_count": 0,
                        "total_duration": 0.0,
                        "note": "SponsorBlock indisponible pour cette video.",
                    }

            description = str(video.get("description") or "")
            detection = detector.analyze_description(
                description,
                declared_paid_promotion=video.get("product_placement_declared"),
                sponsorblock_segment_count=sponsorblock_data.get("segment_count", 0),
            )

            record = {
                # Donnees YouTube (fournies par l'API)
                "video_id": video.get("video_id"),
                "title": video.get("title"),
                "description": video.get("description"),
                "url": video.get("url"),
                "channel_title": video.get("channel_title"),
                "published_at": video.get("published_at"),
                "view_count": video.get("view_count"),
                "like_count": video.get("like_count"),
                "comment_count": video.get("comment_count"),
                "duration_iso": video.get("duration"),
                "tags": video.get("tags", []),
                "thumbnail_default": video.get("thumbnail_default"),
                "thumbnail_medium": video.get("thumbnail_medium"),
                "thumbnail_high": video.get("thumbnail_high"),
                "product_placement_declared": video.get("product_placement_declared"),
                # Resultats detectes (analyse de texte heuristique)
                "sponsors_potentiels": detection["sponsors_potentiels"],
                "confiance": detection["confiance"],
                "verdict": detection["verdict"],
                "partenariat_explicite": detection["partenariat_explicite"],
                "sponsor_confirme": detection["sponsor_confirme"],
                "phrases_detectees": detection["phrases_detectees"],
                "liens_commerciaux": detection["liens_commerciaux"],
                "liens_affiliation": detection["liens_affiliation"],
                "affiliation_detectee": detection["affiliation_detectee"],
                "domaines": detection["domaines"],
                "codes_promo": detection["codes_promo"],
                "justification": detection["justification"],
                # Donnees communautaires externes (SponsorBlock)
                "sponsorblock_segment_count": sponsorblock_data.get("segment_count", 0),
                "sponsorblock_total_duration": sponsorblock_data.get("total_duration", 0.0),
            }
            record["duration_seconds"] = iso8601_to_seconds(video.get("duration"))
            record.update(compute_engagement_metrics(record.get("view_count"), record.get("like_count"), record.get("comment_count")))
            record["youtube_data"] = {
                "video_id": record["video_id"],
                "title": record["title"],
                "url": record["url"],
                "channel_title": record["channel_title"],
                "published_at": record["published_at"],
                "view_count": record["view_count"],
                "like_count": record["like_count"],
                "comment_count": record["comment_count"],
                "thumbnail_high": record["thumbnail_high"],
                "product_placement_declared": record["product_placement_declared"],
            }
            record["calculated_indicators"] = {
                "duration_seconds": record["duration_seconds"],
                "like_rate": record["calculated_like_rate"],
                "comment_rate": record["calculated_comment_rate"],
                "engagement_rate": record["calculated_engagement_rate"],
            }
            record["detected_text_signals"] = {
                "sponsors_potentiels": record["sponsors_potentiels"],
                "phrases_detectees": record["phrases_detectees"],
                "liens_commerciaux": record["liens_commerciaux"],
                "liens_affiliation": record["liens_affiliation"],
                "domaines": record["domaines"],
                "codes_promo": record["codes_promo"],
                "verdict": record["verdict"],
                "confiance": record["confiance"],
            }
            records.append(record)

            if auto_save_step and index % auto_save_step == 0:
                partial_df = _to_dataframe(records)
                partial_df.to_csv("exports/backup_progressif.csv", index=False, encoding="utf-8-sig")

            progress.progress(index / len(videos))

        youtube_api.close()
        sponsorblock.close()
        st.session_state.last_quota_estimate = youtube_api.quota_estimate
        st.session_state.analysis_records = records

        avg_engagement_records = [x.get("calculated_engagement_rate") for x in records if x.get("calculated_engagement_rate") is not None]
        avg_engagement = (sum(avg_engagement_records) / len(avg_engagement_records)) if avg_engagement_records else None
        sponsored_count = sum(1 for x in records if int(x.get("confiance", 0)) >= 50)
        total_views_records = sum(int(x.get("view_count") or 0) for x in records)
        try:
            history_store.add_entry(
                source_type=source_type,
                source_value=source_value,
                analyzed_count=len(records),
                sponsored_count=sponsored_count,
                total_views=total_views_records,
                avg_engagement=avg_engagement,
                quota_estimate=youtube_api.quota_estimate,
            )
        except sqlite3.Error:
            # L'historique ne doit pas bloquer l'analyse utilisateur.
            st.caption("Historique SQLite indisponible pour cette execution.")
        status.text("Analyse terminee.")

    records = st.session_state.analysis_records
    if not records:
        st.info("Lancez une analyse pour afficher les resultats.")
        return

    df = _to_dataframe(records)
    if df.empty:
        st.info("Aucun resultat exploitable.")
        return

    st.subheader("Filtres")
    col1, col2, col3, col4, col5 = st.columns(5)

    sponsor_choices = sorted({item for row in df["sponsors_potentiels"] for item in (row if isinstance(row, list) else [])})
    sponsor_filter = col1.multiselect("Sponsor", sponsor_choices)

    channel_choices = sorted([str(x) for x in df["channel_title"].dropna().unique().tolist()])
    channel_filter = col2.multiselect("Chaine", channel_choices)

    date_series = df["published_date"].dropna()
    if date_series.empty:
        date_filter = None
    else:
        min_date, max_date = min(date_series), max(date_series)
        date_filter = col3.date_input("Periode", value=(min_date, max_date))

    view_min = int(df["view_count"].min())
    view_max = int(df["view_count"].max())
    views_range = col4.slider("Vues", min_value=view_min, max_value=max(view_max, view_min + 1), value=(view_min, view_max))

    min_confidence = col5.slider("Confiance min", min_value=0, max_value=100, value=0)

    with st.expander("Filtrer par contenu", expanded=False):
        c1, c2 = st.columns(2)
        include_raw = c1.text_input(
            "Contient",
            placeholder='ex: vpn, gaming, "carte graphique"',
            help='Termes separes par des virgules. Une expression exacte se met entre guillemets. Majuscules et accents ignores.',
        )
        exclude_raw = c2.text_input("Exclure si contient", placeholder="ex: short, live")
        c3, c4 = st.columns([3, 1])
        content_fields = c3.multiselect(
            "Chercher dans",
            options=list(CONTENT_FIELDS),
            default=["title", "description", "tags"],
            format_func=lambda key: CONTENT_FIELDS[key],
        )
        match_mode = c4.radio("Correspondance", ["Au moins un terme", "Tous les termes"], index=0)
    with st.expander("Plus gros sponsors", expanded=False):
        t1, t2, t3 = st.columns([2, 1, 2])
        top_criterion = t1.selectbox("Classer les sponsors par", list(RANKING_CRITERIA), index=0)
        top_count = t2.number_input("Nombre", min_value=1, max_value=100, value=10, step=1)
        top_only = t3.checkbox(
            "Ne garder que les videos de ces sponsors",
            value=False,
            help="Filtre le tableau, les exports et les graphiques sur les plus gros sponsors du classement.",
        )
    include_terms = parse_terms(include_raw)
    exclude_terms = parse_terms(exclude_raw)

    filtered = df.copy()
    if sponsor_filter:
        filtered = filtered[filtered["sponsors_potentiels"].apply(lambda values: any(x in _as_list(values) for x in sponsor_filter))]
    if channel_filter:
        filtered = filtered[filtered["channel_title"].isin(channel_filter)]
    if date_filter and isinstance(date_filter, tuple) and len(date_filter) == 2:
        start_date, end_date = date_filter
        filtered = filtered[(filtered["published_date"] >= start_date) & (filtered["published_date"] <= end_date)]
    filtered = filtered[(filtered["view_count"] >= views_range[0]) & (filtered["view_count"] <= views_range[1])]
    filtered = filtered[filtered["confiance"] >= min_confidence]
    if (include_terms or exclude_terms) and content_fields:
        match_all = match_mode == "Tous les termes"
        content_mask = filtered.apply(
            lambda row: matches_content(row.to_dict(), include_terms, exclude_terms, content_fields, match_all),
            axis=1,
        )
        filtered = filtered[content_mask.astype(bool)] if not filtered.empty else filtered
        st.caption(f"Filtre contenu : {len(filtered)} video(s) sur {len(df)}.")
    if top_only and not filtered.empty:
        biggest = top_sponsors(filtered.to_dict(orient="records"), int(top_count), top_criterion)
        filtered = filtered[filtered["sponsors_potentiels"].apply(lambda values: any(x in _as_list(values) for x in biggest))]
        st.caption(f"Plus gros sponsors ({top_criterion.lower()}) : {', '.join(biggest) if biggest else 'aucun'}.")
    filtered_records = filtered.to_dict(orient="records")

    st.subheader("Tableau des resultats")
    display_df = filtered.copy()
    display_df["sponsors_potentiels"] = display_df["sponsors_potentiels"].apply(_flatten_sponsors)
    display_df["tags"] = display_df["tags"].apply(_flatten_sponsors)
    display_df["phrases_detectees"] = display_df["phrases_detectees"].apply(_flatten_sponsors)
    display_df["liens_commerciaux"] = display_df["liens_commerciaux"].apply(_flatten_sponsors)
    display_df["liens_affiliation"] = display_df["liens_affiliation"].apply(_flatten_sponsors)
    display_df["domaines"] = display_df["domaines"].apply(_flatten_sponsors)
    display_df["codes_promo"] = display_df["codes_promo"].apply(_flatten_sponsors)
    display_df["justification"] = display_df["justification"].apply(_flatten_sponsors)
    display_df["youtube_data"] = display_df["youtube_data"].astype(str)
    display_df["calculated_indicators"] = display_df["calculated_indicators"].astype(str)
    display_df["detected_text_signals"] = display_df["detected_text_signals"].astype(str)

    st.dataframe(display_df, width="stretch", hide_index=True)
    st.caption("Absence de SponsorBlock ou detection faible != absence certaine de sponsor.")

    csv_bytes = display_df.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")
    excel_bytes = _download_excel_bytes(display_df)
    export_col1, export_col2, export_col3 = st.columns(3)
    now = datetime.now().strftime("%Y%m%d_%H%M%S")
    export_col1.download_button("Exporter CSV", csv_bytes, file_name=f"youtube_sponsors_{now}.csv", mime="text/csv")
    export_col2.download_button(
        "Exporter Excel",
        excel_bytes,
        file_name=f"youtube_sponsors_{now}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    export_col3.download_button(
        "Exporter JSON",
        _download_json_bytes(filtered_records),
        file_name=f"youtube_sponsors_{now}.json",
        mime="application/json",
    )

    st.subheader("Tableau de bord")
    total_videos = len(filtered)
    sponsored_videos = int((filtered["confiance"] >= 50).sum())
    sponsor_ratio = (sponsored_videos / total_videos * 100) if total_videos else 0
    unique_sponsors = len({item for row in filtered["sponsors_potentiels"] for item in (row if isinstance(row, list) else [])})
    total_views = int(filtered["view_count"].sum())
    avg_sponsor_duration = float(filtered["sponsorblock_total_duration"].mean()) if total_videos else 0.0

    avg_engagement = float(filtered["calculated_engagement_rate"].dropna().mean()) if total_videos else 0.0

    m1, m2, m3, m4, m5, m6, m7 = st.columns(7)
    m1.metric("Videos analysees", total_videos)
    m2.metric("Videos avec sponsor detecte", sponsored_videos)
    m3.metric("Taux sponsorise", f"{sponsor_ratio:.1f}%")
    m4.metric("Sponsors differents", unique_sponsors)
    m5.metric("Vues totales", f"{total_views:,}".replace(",", " "))
    m6.metric("Duree moyenne segments sponsorises", f"{avg_sponsor_duration:.1f} s")
    m7.metric("Engagement moyen", f"{avg_engagement:.2f}%")

    st.caption(f"Consommation quota YouTube estimee (derniere analyse): ~{st.session_state.last_quota_estimate} unite(s)")

    st.subheader(f"Top {int(top_count)} des sponsors ({top_criterion.lower()})")
    ranking_df = build_sponsor_ranking(filtered_records, top_criterion).head(int(top_count))
    if ranking_df.empty:
        st.caption("Aucun sponsor detecte dans les videos filtrees.")
    else:
        st.dataframe(ranking_df, width="stretch", hide_index=True)
        rank_column = RANKING_CRITERIA[top_criterion]
        fig_rank = px.bar(
            ranking_df.iloc[::-1],
            x=rank_column,
            y="Sponsor",
            orientation="h",
            hover_data=["Videos", "Vues totales", "Chaines"],
            title=f"Plus gros sponsors - {top_criterion.lower()}",
            template=plot_template,
        )
        st.plotly_chart(fig_rank, width="stretch")
        st.download_button(
            "Telecharger le classement (CSV)",
            ranking_df.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig"),
            file_name=f"top_sponsors_{now}.csv",
            mime="text/csv",
        )

    st.subheader("Comparaison multi-chaines")
    channel_compare_df = build_channel_comparison(filtered_records)
    if channel_compare_df.empty:
        st.caption("Comparaison indisponible : donnees de chaine insuffisantes.")
    else:
        st.dataframe(channel_compare_df, width="stretch", hide_index=True)
        if len(channel_compare_df) > 1:
            fig_compare = px.bar(
                channel_compare_df,
                x="channel_title",
                y="engagement_moyen",
                color="taux_sponsor_potentiel",
                title="Engagement moyen et taux sponsor potentiel par chaine",
                template=plot_template,
            )
            st.plotly_chart(fig_compare, width="stretch")

    exploded = filtered.explode("sponsors_potentiels")
    exploded = exploded[exploded["sponsors_potentiels"].notna() & (exploded["sponsors_potentiels"] != "")]

    g1, g2 = st.columns(2)
    if not exploded.empty:
        sponsor_count = exploded["sponsors_potentiels"].value_counts().reset_index()
        sponsor_count.columns = ["Sponsor", "Occurrences"]
        fig1 = px.bar(sponsor_count, x="Sponsor", y="Occurrences", title="Sponsors les plus frequents", template=plot_template)
        g1.plotly_chart(fig1, width="stretch")

        views_by_sponsor = exploded.groupby("sponsors_potentiels", as_index=False)["view_count"].sum()
        views_by_sponsor.columns = ["Sponsor", "Vues"]
        fig2 = px.bar(views_by_sponsor, x="Sponsor", y="Vues", title="Vues associees a chaque sponsor", template=plot_template)
        g2.plotly_chart(fig2, width="stretch")

        by_channel = exploded.groupby(["channel_title", "sponsors_potentiels"], as_index=False).size()
        by_channel.columns = ["Chaine", "Sponsor", "Occurrences"]
        fig3 = px.bar(by_channel, x="Chaine", y="Occurrences", color="Sponsor", title="Sponsors par chaine", template=plot_template)
        st.plotly_chart(fig3, width="stretch")

    by_month = filtered.copy()
    by_month["month"] = pd.to_datetime(by_month["published_at"], errors="coerce", utc=True).dt.to_period("M").astype(str)
    by_month = by_month[by_month["month"].notna() & (by_month["month"] != "NaT")]
    if not by_month.empty:
        monthly = by_month.groupby("month", as_index=False).size()
        monthly.columns = ["Mois", "Videos sponsorisees"]
        fig4 = px.line(monthly, x="Mois", y="Videos sponsorisees", markers=True, title="Videos sponsorisees par mois", template=plot_template)
        st.plotly_chart(fig4, width="stretch")

    st.subheader("Graphiques Matplotlib")
    mpl_channel = build_channel_engagement_figure(channel_compare_df.to_dict(orient="records") if not channel_compare_df.empty else [])
    if mpl_channel is not None:
        st.pyplot(mpl_channel, clear_figure=True)

    mpl_month = build_monthly_sponsored_figure(filtered)
    if mpl_month is not None:
        st.pyplot(mpl_month, clear_figure=True)


if __name__ == "__main__":
    main()

