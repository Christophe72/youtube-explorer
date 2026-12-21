"""Client YouTube Data API v3 oriente analyse de sponsors."""

from __future__ import annotations

from copy import deepcopy
from time import monotonic, sleep
from typing import Any

import requests


class YouTubeAPIError(Exception):
    """Erreur metier pour les appels YouTube."""


class YouTubeAPI:
    BASE_URL = "https://www.googleapis.com/youtube/v3"

    def __init__(
        self,
        api_key: str,
        *,
        session: requests.Session | None = None,
        timeout: int = 15,
        cache_ttl: int = 120,
        max_retries: int = 2,
        retry_backoff: float = 0.4,
    ) -> None:
        if not isinstance(api_key, str) or not api_key.strip():
            raise YouTubeAPIError("Cle API absente : renseignez YOUTUBE_API_KEY dans .env.")
        self._api_key = api_key.strip()
        self._session = session if session is not None else requests.Session()
        self._timeout = timeout
        self._cache_ttl = cache_ttl
        self._max_retries = max_retries
        self._retry_backoff = retry_backoff
        self._cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self.quota_estimate = 0

    def close(self) -> None:
        self._session.close()

    @staticmethod
    def _required(value: str, *, label: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{label} invalide : valeur non vide attendue.")
        return value.strip()

    def _cache_key(self, endpoint: str, params: dict[str, Any]) -> str:
        return repr((endpoint, sorted(params.items())))

    def _clean_cache(self) -> None:
        now = monotonic()
        self._cache = {k: v for k, v in self._cache.items() if now - v[0] <= self._cache_ttl}

    @staticmethod
    def _translate_http_error(status_code: int, reason: str | None = None) -> str:
        reason = (reason or "").lower()
        if status_code == 400:
            return "Requete incorrecte (HTTP 400)."
        if status_code == 401:
            return "Authentification incorrecte (HTTP 401)."
        if status_code == 403:
            if any(token in reason for token in ["quotaexceeded", "dailylimitexceeded", "ratelimit"]):
                return "Quota YouTube depasse (HTTP 403)."
            if "apikey" in reason or "keyinvalid" in reason:
                return "Cle API invalide ou restreinte (HTTP 403)."
            if "accessnotconfigured" in reason or "forbidden" in reason:
                return "Acces refuse : verifiez l'activation de YouTube Data API v3."
            return "Acces refuse (HTTP 403)."
        if status_code == 404:
            return "Ressource introuvable (HTTP 404)."
        if status_code == 429:
            return "Trop de requetes (HTTP 429)."
        if 500 <= status_code <= 503:
            return "Erreur serveur YouTube temporaire (HTTP 500-503)."
        return f"Erreur YouTube (HTTP {status_code})."

    def _extract_reason(self, payload: dict[str, Any]) -> str | None:
        error = payload.get("error")
        if not isinstance(error, dict):
            return None
        for key in ("errors", "details"):
            entries = error.get(key)
            if isinstance(entries, list):
                for entry in entries:
                    if isinstance(entry, dict) and isinstance(entry.get("reason"), str):
                        return entry["reason"]
        return None

    def _request(self, endpoint: str, params: dict[str, Any], *, use_cache: bool = True) -> dict[str, Any]:
        self._clean_cache()
        cache_key = self._cache_key(endpoint, params)
        if use_cache and cache_key in self._cache:
            return deepcopy(self._cache[cache_key][1])

        last_message = ""
        for attempt in range(self._max_retries + 1):
            try:
                response = self._session.get(
                    f"{self.BASE_URL}/{endpoint}",
                    params=params,
                    headers={"X-Goog-Api-Key": self._api_key},
                    timeout=self._timeout,
                    allow_redirects=False,
                )
            except requests.RequestException:
                if attempt < self._max_retries:
                    sleep(self._retry_backoff * (attempt + 1))
                    continue
                raise YouTubeAPIError("Connexion Internet indisponible ou delai depasse.") from None

            try:
                payload = response.json()
            except ValueError:
                raise YouTubeAPIError(f"Reponse JSON illisible (HTTP {response.status_code}).") from None

            if not isinstance(payload, dict):
                raise YouTubeAPIError("Format JSON inattendu recu depuis YouTube.")

            if response.status_code == 200 and "error" not in payload:
                self.quota_estimate += 1
                if use_cache:
                    self._cache[cache_key] = (monotonic(), deepcopy(payload))
                return payload

            reason = self._extract_reason(payload)
            last_message = self._translate_http_error(response.status_code, reason)
            if response.status_code in {429, 500, 502, 503} and attempt < self._max_retries:
                sleep(self._retry_backoff * (attempt + 1))
                continue
            raise YouTubeAPIError(last_message)

        raise YouTubeAPIError(last_message or "Erreur YouTube inconnue.")

    @staticmethod
    def _chunk_ids(video_ids: list[str], chunk_size: int = 50) -> list[list[str]]:
        return [video_ids[i : i + chunk_size] for i in range(0, len(video_ids), chunk_size)]

    def get_video_details(self, video_id: str) -> dict[str, Any] | None:
        video_id = self._required(video_id, label="Identifiant video")
        payload = self._request(
            "videos",
            {
                "part": "snippet,statistics,contentDetails,paidProductPlacementDetails",
                "id": video_id,
                "maxResults": 1,
            },
        )
        items = payload.get("items", [])
        if not items:
            return None
        return self._normalize_video(items[0])

    def get_playlist_videos(self, playlist_id: str, *, max_videos: int | None = None) -> list[dict[str, Any]]:
        playlist_id = self._required(playlist_id, label="Identifiant playlist")
        video_ids: list[str] = []
        next_page: str | None = None

        while True:
            params: dict[str, Any] = {
                "part": "contentDetails,snippet",
                "playlistId": playlist_id,
                "maxResults": 50,
            }
            if next_page:
                params["pageToken"] = next_page
            payload = self._request("playlistItems", params)
            items = payload.get("items", [])
            for item in items:
                if not isinstance(item, dict):
                    continue
                video_id = item.get("contentDetails", {}).get("videoId")
                if isinstance(video_id, str) and video_id:
                    video_ids.append(video_id)
                    if max_videos is not None and len(video_ids) >= max_videos:
                        break
            if max_videos is not None and len(video_ids) >= max_videos:
                break
            next_page = payload.get("nextPageToken") if isinstance(payload.get("nextPageToken"), str) else None
            if not next_page:
                break

        return self.get_multiple_video_details(video_ids[:max_videos] if max_videos else video_ids)

    def _resolve_channel_id(self, channel_identifier: str) -> str:
        channel_identifier = self._required(channel_identifier, label="Identifiant chaine")
        params: dict[str, Any] = {"part": "id,contentDetails,snippet,statistics"}
        if channel_identifier.startswith("@"):
            params["forHandle"] = channel_identifier
        elif channel_identifier.startswith("UC"):
            params["id"] = channel_identifier
        else:
            # Fallback handle sans @
            params["forHandle"] = f"@{channel_identifier}"

        payload = self._request("channels", params)
        items = payload.get("items", [])
        if not items:
            raise YouTubeAPIError("Chaine introuvable.")
        channel_id = items[0].get("id")
        if not isinstance(channel_id, str) or not channel_id:
            raise YouTubeAPIError("Identifiant de chaine introuvable dans la reponse API.")
        return channel_id

    def get_channel_details(self, channel_identifier: str) -> dict[str, Any] | None:
        channel_id = self._resolve_channel_id(channel_identifier)
        payload = self._request("channels", {"part": "id,snippet,statistics,contentDetails", "id": channel_id})
        items = payload.get("items", [])
        return items[0] if items else None

    def get_channel_uploads_playlist(self, channel_identifier: str) -> str:
        channel_id = self._resolve_channel_id(channel_identifier)
        payload = self._request("channels", {"part": "contentDetails", "id": channel_id})
        items = payload.get("items", [])
        if not items:
            raise YouTubeAPIError("Chaine introuvable.")
        uploads = items[0].get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
        if not isinstance(uploads, str) or not uploads:
            raise YouTubeAPIError("Playlist des mises en ligne introuvable pour cette chaine.")
        return uploads

    def get_channel_videos(self, channel_identifier: str, *, max_videos: int | None = None) -> list[dict[str, Any]]:
        uploads_playlist = self.get_channel_uploads_playlist(channel_identifier)
        return self.get_playlist_videos(uploads_playlist, max_videos=max_videos)

    def get_multiple_video_details(self, video_ids: list[str]) -> list[dict[str, Any]]:
        deduped_ids = [video_id for video_id in dict.fromkeys(video_ids) if isinstance(video_id, str) and video_id.strip()]
        if not deduped_ids:
            return []

        videos: list[dict[str, Any]] = []
        for chunk in self._chunk_ids(deduped_ids, chunk_size=50):
            payload = self._request(
                "videos",
                {
                    "part": "snippet,statistics,contentDetails,paidProductPlacementDetails",
                    "id": ",".join(chunk),
                    "maxResults": 50,
                },
            )
            for item in payload.get("items", []):
                if isinstance(item, dict):
                    videos.append(self._normalize_video(item))
        return videos

    @staticmethod
    def _safe_int(value: Any) -> int | None:
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    def _normalize_video(self, item: dict[str, Any]) -> dict[str, Any]:
        snippet = item.get("snippet", {}) if isinstance(item.get("snippet"), dict) else {}
        stats = item.get("statistics", {}) if isinstance(item.get("statistics"), dict) else {}
        content_details = item.get("contentDetails", {}) if isinstance(item.get("contentDetails"), dict) else {}
        paid = item.get("paidProductPlacementDetails", {}) if isinstance(item.get("paidProductPlacementDetails"), dict) else {}

        video_id = item.get("id") if isinstance(item.get("id"), str) else ""
        return {
            "video_id": video_id or None,
            "title": snippet.get("title"),
            "description": snippet.get("description"),
            "url": f"https://www.youtube.com/watch?v={video_id}" if video_id else None,
            "channel_title": snippet.get("channelTitle"),
            "published_at": snippet.get("publishedAt"),
            "view_count": self._safe_int(stats.get("viewCount")),
            "like_count": self._safe_int(stats.get("likeCount")),
            "comment_count": self._safe_int(stats.get("commentCount")),
            "duration": content_details.get("duration"),
            "tags": snippet.get("tags") if isinstance(snippet.get("tags"), list) else [],
            "product_placement_declared": paid.get("hasPaidProductPlacement") if "hasPaidProductPlacement" in paid else None,
            "raw": item,
        }

