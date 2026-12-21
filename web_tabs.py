"""Onglets Streamlit reprenant les fonctions de l'interface Tkinter (gui.py).

Recherche avancee, Video / Chaine, Commentaires et Analyse chaine s'appuient
sur ``YouTubeService``, comme l'interface de bureau.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Callable, TypeVar

import pandas as pd
import streamlit as st

from config import get_api_key
from services.youtube_service import YouTubeError, YouTubeService

T = TypeVar("T")

# Renvoye par _call_service quand l'appel a echoue (erreur deja affichee).
FAILED: Any = object()

_SEARCH_ORDERS = ["relevance", "date", "viewCount", "rating", "title", "videoCount"]
_VIDEO_COLUMNS = {
    "id": "ID video",
    "title": "Titre",
    "channelTitle": "Chaine",
    "publishedAt": "Publication",
    "viewCount": "Vues",
    "likeCount": "Likes",
    "commentCount": "Commentaires",
    "durationSeconds": "Duree (s)",
    "url": "URL",
    "channelId": "ID chaine",
}
_COMMENT_COLUMNS = {
    "authorDisplayName": "Auteur",
    "textDisplay": "Commentaire",
    "likeCount": "Likes",
    "publishedAt": "Publie",
    "isReply": "Reponse",
    "commentId": "ID commentaire",
    "parentCommentId": "Parent",
}


def _call_service(action: Callable[[YouTubeService], T], spinner: str) -> T:
    """Executer un appel API ; en cas d'erreur, l'afficher (cle jamais affichee) et renvoyer FAILED."""
    api_key = get_api_key()
    if not api_key:
        st.error("Cle API absente : renseignez YOUTUBE_API_KEY dans .env.")
        return FAILED
    try:
        service = YouTubeService(api_key)
    except YouTubeError as error:
        st.error(str(error))
        return FAILED
    try:
        with st.spinner(spinner):
            return action(service)
    except (YouTubeError, ValueError) as error:
        st.error(str(error))
        return FAILED
    finally:
        service.close()


def _iso(value: date | None) -> str:
    return value.isoformat() if isinstance(value, date) else ""


def _optional_int(value: float | int | None) -> int | None:
    return int(value) if value is not None else None


def _video_table(rows: list[dict[str, Any]]) -> None:
    if not rows:
        st.info("Aucun resultat.")
        return
    df = pd.DataFrame(rows)
    columns = [column for column in _VIDEO_COLUMNS if column in df.columns]
    st.dataframe(
        df[columns].rename(columns=_VIDEO_COLUMNS),
        width="stretch",
        hide_index=True,
        column_config={"URL": st.column_config.LinkColumn("URL")},
    )


def _csv_button(rows: list[dict[str, Any]], label: str, prefix: str, key: str) -> None:
    if not rows:
        return
    df = pd.DataFrame(rows)
    for column in df.columns:
        if df[column].apply(lambda value: isinstance(value, (list, dict))).any():
            df[column] = df[column].astype(str)
    now = datetime.now().strftime("%Y%m%d_%H%M%S")
    st.download_button(
        label,
        df.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"{prefix}_{now}.csv",
        mime="text/csv",
        key=key,
    )


# --------------------------------------------------------------------------- #
# Recherche avancee
# --------------------------------------------------------------------------- #
def render_search_tab() -> None:
    state = st.session_state
    state.setdefault("search_rows", [])
    state.setdefault("search_next_token", None)

    with st.form("search_form"):
        c1, c2 = st.columns(2)
        query = c1.text_input("Mots-cles de recherche")
        keyword = c2.text_input("Mot-cle local (titre, description, tags)")
        c3, c4, c5, c6 = st.columns(4)
        published_after = c3.date_input("Publie apres", value=None, format="YYYY-MM-DD")
        published_before = c4.date_input("Publie avant", value=None, format="YYYY-MM-DD")
        language = c5.text_input("Langue (ex. fr)")
        region = c6.text_input("Region (ex. FR)")
        c7, c8, c9, c10 = st.columns(4)
        min_views = c7.number_input("Vues min", min_value=0, value=None, step=1000)
        max_views = c8.number_input("Vues max", min_value=0, value=None, step=1000)
        min_duration = c9.number_input("Duree min (s)", min_value=0, value=None, step=60)
        max_duration = c10.number_input("Duree max (s)", min_value=0, value=None, step=60)
        c11, c12, c13 = st.columns(3)
        category = c11.text_input("Categorie ID (ex. 28 = Science & Tech)")
        order = c12.selectbox("Ordre", _SEARCH_ORDERS)
        page_size = c13.selectbox("Resultats par page", [10, 20, 30, 50], index=1)
        submitted = st.form_submit_button("Rechercher", type="primary")

    filters = {
        "keyword": keyword.strip(),
        "published_after": _iso(published_after),
        "published_before": _iso(published_before),
        "relevance_language": language.strip(),
        "region_code": region.strip(),
        "min_views": _optional_int(min_views),
        "max_views": _optional_int(max_views),
        "min_duration_seconds": _optional_int(min_duration),
        "max_duration_seconds": _optional_int(max_duration),
        "category_id": category.strip(),
        "order": order,
    }

    if submitted:
        if not query.strip():
            st.warning("Veuillez saisir des mots-cles de recherche.")
        else:
            result = _call_service(
                lambda service: service.search_videos_advanced_page(query.strip(), max_results=page_size, filters=filters),
                "Recherche en cours...",
            )
            if result is not FAILED:
                rows, next_token, info = result
                state.search_rows = rows
                state.search_next_token = next_token
                state.search_params = (query.strip(), page_size, filters)
                state.search_info = info

    if state.get("search_info"):
        info = state.search_info
        st.caption(
            f"Filtres API : {', '.join(info['native']) or 'aucun'} | "
            f"Filtres locaux : {', '.join(info['local']) or 'aucun'}"
        )

    if state.search_next_token and st.button("Charger plus", key="search_more"):
        saved_query, saved_size, saved_filters = state.search_params
        token = state.search_next_token
        result = _call_service(
            lambda service: service.search_videos_advanced_page(
                saved_query, max_results=saved_size, page_token=token, filters=saved_filters
            ),
            "Chargement des resultats suivants...",
        )
        if result is not FAILED:
            rows, next_token, _info = result
            state.search_rows = state.search_rows + rows
            state.search_next_token = next_token
            st.rerun()

    if state.search_rows:
        st.caption(f"{len(state.search_rows)} video(s)")
        _video_table(state.search_rows)
        _csv_button(state.search_rows, "Exporter CSV", "recherche", "search_csv")


# --------------------------------------------------------------------------- #
# Video / Chaine
# --------------------------------------------------------------------------- #
def _show_video(video: dict[str, Any]) -> None:
    snippet = video.get("snippet", {}) if isinstance(video.get("snippet"), dict) else {}
    content = video.get("contentDetails", {}) if isinstance(video.get("contentDetails"), dict) else {}
    stats = video.get("statistics", {}) if isinstance(video.get("statistics"), dict) else {}
    video_id = str(video.get("id") or "")
    channel_id = str(snippet.get("channelId") or "")
    thumbnails = snippet.get("thumbnails", {}) if isinstance(snippet.get("thumbnails"), dict) else {}
    thumb = (thumbnails.get("medium") or thumbnails.get("default") or {}).get("url")

    left, right = st.columns([1, 2])
    if thumb:
        left.image(thumb)
    right.markdown(f"### {snippet.get('title', '')}")
    right.markdown(f"**Chaine :** {snippet.get('channelTitle', '')}  \n**Publie :** {snippet.get('publishedAt', '')}  \n**Duree :** {content.get('duration', '')}")
    right.markdown(f"[Ouvrir la video](https://www.youtube.com/watch?v={video_id})" + (f" · [Ouvrir la chaine](https://www.youtube.com/channel/{channel_id})" if channel_id else ""))
    m1, m2, m3 = st.columns(3)
    m1.metric("Vues", f"{int(stats.get('viewCount', 0)):,}".replace(",", " ") if stats.get("viewCount") else "n/a")
    m2.metric("Likes", f"{int(stats.get('likeCount', 0)):,}".replace(",", " ") if stats.get("likeCount") else "n/a")
    m3.metric("Commentaires", f"{int(stats.get('commentCount', 0)):,}".replace(",", " ") if stats.get("commentCount") else "n/a")
    with st.expander("Description"):
        st.text(str(snippet.get("description") or ""))


def _show_channel(channel: dict[str, Any]) -> None:
    snippet = channel.get("snippet", {}) if isinstance(channel.get("snippet"), dict) else {}
    stats = channel.get("statistics", {}) if isinstance(channel.get("statistics"), dict) else {}
    channel_id = str(channel.get("id") or "")
    thumbnails = snippet.get("thumbnails", {}) if isinstance(snippet.get("thumbnails"), dict) else {}
    thumb = (thumbnails.get("medium") or thumbnails.get("default") or {}).get("url")

    left, right = st.columns([1, 4])
    if thumb:
        left.image(thumb, width=120)
    right.markdown(f"### {snippet.get('title', '')}")
    right.markdown(f"**Creee le :** {snippet.get('publishedAt', '')}  \n[Ouvrir la chaine](https://www.youtube.com/channel/{channel_id})")

    def fmt(key: str) -> str:
        value = stats.get(key)
        return f"{int(value):,}".replace(",", " ") if value not in (None, "") else "n/a"

    m1, m2, m3 = st.columns(3)
    m1.metric("Abonnes", fmt("subscriberCount"))
    m2.metric("Videos", fmt("videoCount"))
    m3.metric("Vues totales", fmt("viewCount"))
    with st.expander("Description"):
        st.text(str(snippet.get("description") or ""))


def render_video_channel_tab() -> None:
    state = st.session_state
    col_video, col_channel = st.columns(2)
    with col_video.form("video_form"):
        video_value = st.text_input("ID ou URL de la video")
        video_submitted = st.form_submit_button("Details video", type="primary")
    with col_channel.form("channel_form"):
        channel_value = st.text_input("ID, @handle ou URL de la chaine")
        channel_submitted = st.form_submit_button("Details chaine", type="primary")

    if video_submitted:
        if not video_value.strip():
            st.warning("Veuillez saisir un identifiant ou une URL de video.")
        else:
            video = _call_service(lambda service: service.get_video_details(video_value.strip()), "Chargement de la video...")
            if video is not FAILED:
                state.detail_kind, state.detail_payload = ("video", video) if video else (None, None)
                if video is None:
                    st.warning("Video introuvable ou inaccessible.")
    if channel_submitted:
        if not channel_value.strip():
            st.warning("Veuillez saisir un identifiant, @handle ou URL de chaine.")
        else:
            channel = _call_service(lambda service: service.get_channel_details(channel_value.strip()), "Chargement de la chaine...")
            if channel is not FAILED:
                state.detail_kind, state.detail_payload = ("channel", channel) if channel else (None, None)
                if channel is None:
                    st.warning("Chaine introuvable ou inaccessible.")

    kind = state.get("detail_kind")
    payload = state.get("detail_payload")
    if kind == "video" and payload:
        _show_video(payload)
    elif kind == "channel" and payload:
        _show_channel(payload)


# --------------------------------------------------------------------------- #
# Commentaires
# --------------------------------------------------------------------------- #
def render_comments_tab() -> None:
    state = st.session_state
    state.setdefault("comment_rows", [])
    state.setdefault("comment_next_token", None)

    with st.form("comments_form"):
        c1, c2 = st.columns([2, 1])
        video_value = c1.text_input("ID ou URL de la video")
        keyword = c2.text_input("Mot-cle")
        c3, c4, c5 = st.columns(3)
        author = c3.text_input("Auteur")
        date_from = c4.date_input("Date min", value=None, format="YYYY-MM-DD")
        date_to = c5.date_input("Date max", value=None, format="YYYY-MM-DD")
        c6, c7, c8 = st.columns(3)
        order = c6.selectbox("Ordre", ["time", "relevance"], format_func=lambda v: "Plus recents" if v == "time" else "Pertinence")
        page_size = c7.selectbox("Resultats par page", [20, 50, 100])
        sort_likes = c8.checkbox("Trier par likes (decroissant)")
        submitted = st.form_submit_button("Charger les commentaires", type="primary")

    params = {
        "order": order,
        "keyword": keyword.strip() or None,
        "author": author.strip() or None,
        "date_from": _iso(date_from) or None,
        "date_to": _iso(date_to) or None,
        "sort_by_likes_desc": sort_likes,
    }

    if submitted:
        if not video_value.strip():
            st.warning("Veuillez saisir un identifiant ou une URL de video.")
        else:
            result = _call_service(
                lambda service: service.get_video_comments_with_replies_page(video_value.strip(), max_results=page_size, **params),
                "Chargement des commentaires...",
            )
            if result is not FAILED:
                rows, next_token = result
                state.comment_rows = rows
                state.comment_next_token = next_token
                state.comment_params = (video_value.strip(), page_size, params)

    if state.comment_next_token and st.button("Charger plus", key="comments_more"):
        saved_video, saved_size, saved_params = state.comment_params
        token = state.comment_next_token
        result = _call_service(
            lambda service: service.get_video_comments_with_replies_page(
                saved_video, max_results=saved_size, page_token=token, **saved_params
            ),
            "Chargement des commentaires suivants...",
        )
        if result is not FAILED:
            rows, next_token = result
            state.comment_rows = state.comment_rows + rows
            state.comment_next_token = next_token
            st.rerun()

    rows = state.comment_rows
    if rows:
        st.caption(f"{len(rows)} commentaire(s), reponses incluses")
        df = pd.DataFrame(rows)
        columns = [column for column in _COMMENT_COLUMNS if column in df.columns]
        st.dataframe(df[columns].rename(columns=_COMMENT_COLUMNS), width="stretch", hide_index=True)
        _csv_button(rows, "Exporter CSV", "commentaires", "comments_csv")
    elif submitted:
        st.info("Aucun commentaire (ou commentaires desactives).")


# --------------------------------------------------------------------------- #
# Analyse chaine
# --------------------------------------------------------------------------- #
def render_channel_analysis_tab() -> None:
    state = st.session_state
    with st.form("channel_analysis_form"):
        c1, c2, c3 = st.columns([3, 1, 1])
        channel_value = c1.text_input("ID, @handle ou URL de la chaine")
        latest_limit = c2.number_input("Dernieres videos", min_value=1, max_value=50, value=10)
        popular_limit = c3.number_input("Videos populaires", min_value=1, max_value=50, value=10)
        submitted = st.form_submit_button("Analyser la chaine", type="primary")

    if submitted:
        if not channel_value.strip():
            st.warning("Veuillez saisir un identifiant, @handle ou URL de chaine.")
        else:
            result = _call_service(
                lambda service: service.analyze_channel(
                    channel_value.strip(), latest_limit=int(latest_limit), popular_limit=int(popular_limit)
                ),
                "Analyse de la chaine en cours...",
            )
            if result is not FAILED:
                if result.get("channel") is None:
                    st.warning("Chaine introuvable ou inaccessible.")
                    state.channel_analysis = None
                else:
                    state.channel_analysis = result

    analysis = state.get("channel_analysis")
    if not analysis:
        return

    _show_channel(analysis["channel"])
    stats = analysis.get("stats", {})

    def avg(key: str) -> str:
        value = stats.get(key)
        return f"{round(value):,}".replace(",", " ") if isinstance(value, (int, float)) else "n/a"

    m1, m2 = st.columns(2)
    m1.metric("Vues moyennes (dernieres videos)", avg("latestAverageViews"))
    m2.metric("Vues moyennes (videos populaires)", avg("popularAverageViews"))

    keywords = analysis.get("top_keywords", [])
    if keywords:
        st.subheader("Mots-cles dominants")
        st.bar_chart(pd.DataFrame(keywords).set_index("keyword")["count"])

    st.subheader("Videos populaires")
    _video_table(analysis.get("popular_videos", []))
    st.subheader("Dernieres publications")
    _video_table(analysis.get("latest_videos", []))
    _csv_button(
        list(analysis.get("popular_videos", [])) + list(analysis.get("latest_videos", [])),
        "Exporter CSV",
        "analyse_chaine",
        "channel_csv",
    )
