"""Client YouTube Data API v3 avec erreurs publiques sans données sensibles."""

from collections import Counter
from copy import deepcopy
from datetime import datetime
import re
from time import monotonic
from typing import Any

import requests

from services.input_resolver import resolve_channel_identifier, resolve_playlist_id, resolve_video_id


class YouTubeError(Exception):
    """Erreur présentable à l'utilisateur sans exposer la requête HTTP."""


class YouTubeService:
    BASE_URL = "https://www.googleapis.com/youtube/v3"

    def __init__(self, api_key: str, session: requests.Session | None = None) -> None:
        if not api_key or not api_key.strip():
            raise YouTubeError("Clé API absente : renseignez YOUTUBE_API_KEY dans le fichier .env local.")
        self._api_key = api_key.strip()
        self._session = session if session is not None else requests.Session()
        self._cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self.last_status_code: int | None = None

    def close(self) -> None:
        self._session.close()

    @staticmethod
    def _required(value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Veuillez saisir une valeur non vide.")
        return value.strip()

    @staticmethod
    def _limit(value: int, maximum: int = 50) -> int:
        if type(value) is not int or not 1 <= value <= maximum:
            raise ValueError(f"Le nombre de résultats doit être compris entre 1 et {maximum}.")
        return value

    def _request(self, endpoint: str, params: dict[str, Any], *, cache: bool = True) -> dict[str, Any]:
        cache_key = repr((endpoint, sorted(params.items())))
        now = monotonic()
        self.last_status_code = None
        self._cache = {k: v for k, v in self._cache.items() if now - v[0] < 60}
        if cache and cache_key in self._cache:
            return deepcopy(self._cache[cache_key][1])
        try:
            # La clé reste dans un en-tête : elle n'apparaît pas dans l'URL.
            response = self._session.get(
                f"{self.BASE_URL}/{endpoint}", params=params,
                headers={"X-Goog-Api-Key": self._api_key},
                timeout=15, allow_redirects=False,
            )
        except requests.RequestException:
            raise YouTubeError("Erreur réseau ou délai de 15 secondes dépassé. Réessayez plus tard.") from None
        self.last_status_code = response.status_code
        try:
            data = response.json()
        except ValueError:
            raise YouTubeError(f"Réponse JSON illisible (HTTP {response.status_code}).") from None
        if not isinstance(data, dict):
            raise YouTubeError("Format JSON inattendu.")
        if response.status_code != 200 or "error" in data:
            error = data.get("error", {})
            error = error if isinstance(error, dict) else {}
            reasons = set()
            for field in ("errors", "details"):
                entries = error.get(field, [])
                if isinstance(entries, list):
                    for entry in entries:
                        if isinstance(entry, dict) and isinstance(entry.get("reason"), str):
                            reasons.add(entry["reason"])
            if reasons & {"quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded", "userRateLimitExceeded"} or response.status_code == 429:
                message = "Quota YouTube dépassé ou limite de requêtes atteinte. Réessayez plus tard."
            elif reasons & {"keyInvalid", "API_KEY_INVALID", "badRequest"} or response.status_code == 401:
                message = "Clé API invalide ou requête refusée : vérifiez la configuration locale."
            elif "commentsDisabled" in reasons:
                message = "Les commentaires sont désactivés pour cette vidéo."
            elif response.status_code == 403:
                message = "Accès refusé (HTTP 403). Vérifiez l'activation de l'API et les restrictions de la clé."
            else:
                message = f"Échec de la requête YouTube (HTTP {response.status_code})."
            raise YouTubeError(message)
        if not isinstance(data.get("items"), list) or any(not isinstance(item, dict) for item in data["items"]):
            raise YouTubeError("Réponse JSON inattendue : liste items absente ou invalide.")
        if cache:
            if len(self._cache) >= 128:
                self._cache.pop(next(iter(self._cache)))
            self._cache[cache_key] = (monotonic(), deepcopy(data))
        return data

    @staticmethod
    def _parse_iso8601_duration_to_seconds(value: str | None) -> int | None:
        if not isinstance(value, str) or not value:
            return None
        pattern = re.compile(
            r"^P"
            r"(?:(?P<days>\d+)D)?"
            r"(?:T"
            r"(?:(?P<hours>\d+)H)?"
            r"(?:(?P<minutes>\d+)M)?"
            r"(?:(?P<seconds>\d+)S)?"
            r")?$"
        )
        match = pattern.match(value.strip())
        if not match:
            return None
        days = int(match.group("days") or 0)
        hours = int(match.group("hours") or 0)
        minutes = int(match.group("minutes") or 0)
        seconds = int(match.group("seconds") or 0)
        return days * 86400 + hours * 3600 + minutes * 60 + seconds

    @staticmethod
    def _parse_rfc3339(value: str | None) -> datetime | None:
        if not isinstance(value, str) or not value.strip():
            return None
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None

    @staticmethod
    def _to_rfc3339_start(value: str | None) -> str | None:
        if not isinstance(value, str) or not value.strip():
            return None
        raw = value.strip()
        if "T" in raw:
            return raw if raw.endswith("Z") else f"{raw}Z"
        return f"{raw}T00:00:00Z"

    @staticmethod
    def _to_rfc3339_end(value: str | None) -> str | None:
        if not isinstance(value, str) or not value.strip():
            return None
        raw = value.strip()
        if "T" in raw:
            return raw if raw.endswith("Z") else f"{raw}Z"
        return f"{raw}T23:59:59Z"

    @staticmethod
    def _safe_int(value: Any) -> int | None:
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _extract_video_id(video: dict[str, Any]) -> str | None:
        identifier = video.get("id")
        if isinstance(identifier, dict):
            nested = identifier.get("videoId")
            return nested if isinstance(nested, str) and nested else None
        if isinstance(identifier, str) and identifier:
            return identifier
        nested_content = video.get("contentDetails", {})
        if isinstance(nested_content, dict):
            candidate = nested_content.get("videoId")
            if isinstance(candidate, str) and candidate:
                return candidate
        return None

    def _normalize_video_row(self, item: dict[str, Any]) -> dict[str, Any]:
        snippet = item.get("snippet", {}) if isinstance(item.get("snippet"), dict) else {}
        statistics = item.get("statistics", {}) if isinstance(item.get("statistics"), dict) else {}
        content = item.get("contentDetails", {}) if isinstance(item.get("contentDetails"), dict) else {}
        video_id = self._extract_video_id(item) or ""
        duration_iso = content.get("duration") if isinstance(content.get("duration"), str) else None
        paid = item.get("paidProductPlacementDetails", {}) if isinstance(item.get("paidProductPlacementDetails"), dict) else {}
        return {
            "id": video_id,
            "title": snippet.get("title", ""),
            "description": snippet.get("description", ""),
            "channelTitle": snippet.get("channelTitle", ""),
            "channelId": snippet.get("channelId", ""),
            "publishedAt": snippet.get("publishedAt"),
            "duration": duration_iso,
            "durationSeconds": self._parse_iso8601_duration_to_seconds(duration_iso),
            "viewCount": self._safe_int(statistics.get("viewCount")),
            "likeCount": self._safe_int(statistics.get("likeCount")),
            "commentCount": self._safe_int(statistics.get("commentCount")),
            "tags": snippet.get("tags", []) if isinstance(snippet.get("tags"), list) else [],
            "url": f"https://www.youtube.com/watch?v={video_id}" if video_id else "",
            "product_placement_declared": paid.get("hasPaidProductPlacement") if "hasPaidProductPlacement" in paid else None,
        }

    def _get_videos_by_ids(self, video_ids: list[str]) -> list[dict[str, Any]]:
        cleaned_ids = [video_id for video_id in dict.fromkeys(video_ids) if isinstance(video_id, str) and video_id.strip()]
        if not cleaned_ids:
            return []
        rows: list[dict[str, Any]] = []
        for start in range(0, len(cleaned_ids), 50):
            chunk = cleaned_ids[start : start + 50]
            payload = self._request(
                "videos",
                {"part": "snippet,contentDetails,statistics,paidProductPlacementDetails", "id": ",".join(chunk), "maxResults": len(chunk)},
            )
            for item in payload["items"]:
                rows.append(self._normalize_video_row(item))
        return rows

    def get_videos_details(self, video_ids: list[str]) -> list[dict[str, Any]]:
        """Details normalises de plusieurs videos (1 unite de quota par lot de 50)."""
        return self._get_videos_by_ids(video_ids)

    @staticmethod
    def _match_keyword(haystack: str, keyword: str) -> bool:
        return keyword.lower() in haystack.lower()

    def _apply_video_local_filters(self, rows: list[dict[str, Any]], filters: dict[str, Any]) -> list[dict[str, Any]]:
        keyword = str(filters.get("keyword") or "").strip()
        min_views = self._safe_int(filters.get("min_views"))
        max_views = self._safe_int(filters.get("max_views"))
        min_duration = self._safe_int(filters.get("min_duration_seconds"))
        max_duration = self._safe_int(filters.get("max_duration_seconds"))
        date_from = self._parse_rfc3339(self._to_rfc3339_start(filters.get("published_after")))
        date_to = self._parse_rfc3339(self._to_rfc3339_end(filters.get("published_before")))

        filtered: list[dict[str, Any]] = []
        for row in rows:
            title = str(row.get("title") or "")
            description = str(row.get("description") or "")
            tags = row.get("tags", [])
            tags_text = " ".join(str(tag) for tag in tags) if isinstance(tags, list) else ""
            if keyword and not any(
                self._match_keyword(text, keyword)
                for text in (title, description, tags_text)
            ):
                continue

            view_count = self._safe_int(row.get("viewCount"))
            if min_views is not None and (view_count is None or view_count < min_views):
                continue
            if max_views is not None and (view_count is None or view_count > max_views):
                continue

            duration_seconds = self._safe_int(row.get("durationSeconds"))
            if min_duration is not None and (duration_seconds is None or duration_seconds < min_duration):
                continue
            if max_duration is not None and (duration_seconds is None or duration_seconds > max_duration):
                continue

            published_at = self._parse_rfc3339(row.get("publishedAt"))
            if date_from is not None and (published_at is None or published_at < date_from):
                continue
            if date_to is not None and (published_at is None or published_at > date_to):
                continue
            filtered.append(row)
        return filtered

    def search_videos_advanced_page(
        self,
        query: str,
        *,
        max_results: int = 10,
        page_token: str | None = None,
        filters: dict[str, Any] | None = None,
    ) -> tuple[list[dict[str, Any]], str | None, dict[str, list[str]]]:
        prepared_filters = filters or {}
        params: dict[str, Any] = {
            "part": "snippet",
            "type": "video",
            "q": self._required(query),
            "maxResults": self._limit(max_results, 50),
        }
        native_filters: list[str] = []
        local_filters: list[str] = []

        published_after = self._to_rfc3339_start(prepared_filters.get("published_after"))
        if published_after:
            params["publishedAfter"] = published_after
            native_filters.append("published_after")
            local_filters.append("published_after")
        published_before = self._to_rfc3339_end(prepared_filters.get("published_before"))
        if published_before:
            params["publishedBefore"] = published_before
            native_filters.append("published_before")
            local_filters.append("published_before")
        relevance_language = str(prepared_filters.get("relevance_language") or "").strip()
        if relevance_language:
            params["relevanceLanguage"] = relevance_language
            native_filters.append("relevance_language")
        region_code = str(prepared_filters.get("region_code") or "").strip()
        if region_code:
            params["regionCode"] = region_code
            native_filters.append("region_code")
        category_id = str(prepared_filters.get("category_id") or "").strip()
        if category_id:
            params["videoCategoryId"] = category_id
            native_filters.append("category_id")
        order = str(prepared_filters.get("order") or "").strip()
        if order:
            params["order"] = order
            native_filters.append("order")
        if page_token:
            params["pageToken"] = self._required(page_token)

        if self._safe_int(prepared_filters.get("min_views")) is not None:
            local_filters.append("min_views")
        if self._safe_int(prepared_filters.get("max_views")) is not None:
            local_filters.append("max_views")
        if self._safe_int(prepared_filters.get("min_duration_seconds")) is not None:
            local_filters.append("min_duration_seconds")
        if self._safe_int(prepared_filters.get("max_duration_seconds")) is not None:
            local_filters.append("max_duration_seconds")
        if str(prepared_filters.get("keyword") or "").strip():
            local_filters.append("keyword")

        data = self._request("search", params)
        video_ids = []
        for item in data["items"]:
            video_id = self._extract_video_id(item)
            if video_id:
                video_ids.append(video_id)
        rows = self._get_videos_by_ids(video_ids)
        filtered_rows = self._apply_video_local_filters(rows, prepared_filters)
        next_token = data.get("nextPageToken") if isinstance(data.get("nextPageToken"), str) else None
        return filtered_rows, next_token, {"native": native_filters, "local": local_filters}

    def test_connection(self) -> bool:
        """Effectuer une vraie requête videoCategories.list, sans cache (1 unité)."""
        self._request("videoCategories", {"part": "snippet", "regionCode": "FR", "fields": "items(id)"}, cache=False)
        return self.last_status_code == 200

    def search_videos(self, query: str, max_results: int = 10) -> list[dict[str, Any]]:
        return self._request("search", {"part": "snippet", "type": "video", "q": self._required(query), "maxResults": self._limit(max_results)})["items"]

    def search_videos_page(
        self,
        query: str,
        max_results: int = 10,
        page_token: str | None = None,
    ) -> tuple[list[dict[str, Any]], str | None]:
        params: dict[str, Any] = {
            "part": "snippet",
            "type": "video",
            "q": self._required(query),
            "maxResults": self._limit(max_results),
        }
        if page_token:
            params["pageToken"] = self._required(page_token)
        data = self._request("search", params)
        next_token = data.get("nextPageToken") if isinstance(data.get("nextPageToken"), str) else None
        return data["items"], next_token

    def get_video_details(self, video_id: str) -> dict[str, Any] | None:
        resolved_video_id = resolve_video_id(video_id)
        items = self._request("videos", {"part": "snippet,contentDetails,statistics,paidProductPlacementDetails", "id": resolved_video_id})["items"]
        return items[0] if items else None

    def get_video_statistics(self, video_id: str) -> dict[str, int | None] | None:
        """Réutiliser les détails en cache ; None signifie vidéo introuvable."""
        video = self.get_video_details(video_id)
        if video is None:
            return None
        stats = video.get("statistics", {})
        try:
            return {key: int(stats[key]) if key in stats else None for key in ("viewCount", "likeCount", "commentCount")}
        except (TypeError, ValueError):
            raise YouTubeError("Statistiques JSON invalides.") from None

    def get_channel_details(self, channel_id: str) -> dict[str, Any] | None:
        resolved_channel = resolve_channel_identifier(channel_id)
        if resolved_channel.startswith("@"):
            params = {"part": "snippet,statistics,contentDetails", "forHandle": resolved_channel}
        else:
            params = {"part": "snippet,statistics,contentDetails", "id": self._required(resolved_channel)}
        items = self._request("channels", params)["items"]
        return items[0] if items else None

    def get_video_comments(self, video_id: str, max_results: int = 20) -> list[dict[str, Any]]:
        """Renvoyer les commentaires principaux, sans les réponses ni pagination."""
        resolved_video_id = resolve_video_id(video_id)
        items = self._request("commentThreads", {"part": "snippet", "videoId": resolved_video_id, "maxResults": self._limit(max_results, 100), "textFormat": "plainText", "order": "time"})["items"]
        try:
            return [item["snippet"]["topLevelComment"]["snippet"] for item in items]
        except (KeyError, TypeError):
            raise YouTubeError("Format JSON des commentaires inattendu.") from None

    def get_video_comments_page(
        self,
        video_id: str,
        max_results: int = 20,
        page_token: str | None = None,
    ) -> tuple[list[dict[str, Any]], str | None]:
        resolved_video_id = resolve_video_id(video_id)
        params: dict[str, Any] = {
            "part": "snippet",
            "videoId": resolved_video_id,
            "maxResults": self._limit(max_results, 100),
            "textFormat": "plainText",
            "order": "time",
        }
        if page_token:
            params["pageToken"] = self._required(page_token)
        items_data = self._request("commentThreads", params)
        try:
            comments = [item["snippet"]["topLevelComment"]["snippet"] for item in items_data["items"]]
        except (KeyError, TypeError):
            raise YouTubeError("Format JSON des commentaires inattendu.") from None
        next_token = items_data.get("nextPageToken") if isinstance(items_data.get("nextPageToken"), str) else None
        return comments, next_token

    def get_video_comments_with_replies_page(
        self,
        video_id: str,
        *,
        max_results: int = 20,
        page_token: str | None = None,
        order: str = "time",
        keyword: str | None = None,
        author: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        sort_by_likes_desc: bool = False,
    ) -> tuple[list[dict[str, Any]], str | None]:
        resolved_video_id = resolve_video_id(video_id)
        sort_order = order if order in {"time", "relevance"} else "time"
        params: dict[str, Any] = {
            "part": "snippet,replies",
            "videoId": resolved_video_id,
            "maxResults": self._limit(max_results, 100),
            "textFormat": "plainText",
            "order": sort_order,
        }
        if page_token:
            params["pageToken"] = self._required(page_token)
        payload = self._request("commentThreads", params)
        rows: list[dict[str, Any]] = []
        try:
            for item in payload["items"]:
                top_comment = item["snippet"]["topLevelComment"]
                top_snippet = top_comment["snippet"]
                top_id = top_comment.get("id")
                rows.append(
                    {
                        "commentId": top_id,
                        "parentCommentId": None,
                        "authorDisplayName": top_snippet.get("authorDisplayName", ""),
                        "textDisplay": top_snippet.get("textDisplay", ""),
                        "likeCount": self._safe_int(top_snippet.get("likeCount")) or 0,
                        "publishedAt": top_snippet.get("publishedAt"),
                        "updatedAt": top_snippet.get("updatedAt"),
                        "isReply": False,
                    }
                )
                replies = item.get("replies", {}).get("comments", [])
                if isinstance(replies, list):
                    for reply in replies:
                        if not isinstance(reply, dict):
                            continue
                        reply_snippet = reply.get("snippet", {})
                        if not isinstance(reply_snippet, dict):
                            continue
                        rows.append(
                            {
                                "commentId": reply.get("id"),
                                "parentCommentId": top_id,
                                "authorDisplayName": reply_snippet.get("authorDisplayName", ""),
                                "textDisplay": reply_snippet.get("textDisplay", ""),
                                "likeCount": self._safe_int(reply_snippet.get("likeCount")) or 0,
                                "publishedAt": reply_snippet.get("publishedAt"),
                                "updatedAt": reply_snippet.get("updatedAt"),
                                "isReply": True,
                            }
                        )
        except (KeyError, TypeError):
            raise YouTubeError("Format JSON des commentaires inattendu.") from None

        filtered = rows
        keyword_value = str(keyword or "").strip().lower()
        author_value = str(author or "").strip().lower()
        dt_from = self._parse_rfc3339(self._to_rfc3339_start(date_from))
        dt_to = self._parse_rfc3339(self._to_rfc3339_end(date_to))
        if keyword_value:
            filtered = [row for row in filtered if keyword_value in str(row.get("textDisplay", "")).lower()]
        if author_value:
            filtered = [row for row in filtered if author_value in str(row.get("authorDisplayName", "")).lower()]
        if dt_from is not None:
            filtered = [row for row in filtered if (self._parse_rfc3339(row.get("publishedAt")) or datetime.min.replace(tzinfo=dt_from.tzinfo)) >= dt_from]
        if dt_to is not None:
            filtered = [row for row in filtered if (self._parse_rfc3339(row.get("publishedAt")) or datetime.max.replace(tzinfo=dt_to.tzinfo)) <= dt_to]
        if sort_by_likes_desc:
            filtered = sorted(filtered, key=lambda row: int(row.get("likeCount") or 0), reverse=True)

        next_token = payload.get("nextPageToken") if isinstance(payload.get("nextPageToken"), str) else None
        return filtered, next_token

    def get_channel_videos(self, channel_id: str, max_results: int = 10) -> list[dict[str, Any]]:
        """Lire la playlist des mises en ligne pour éviter une recherche supplémentaire."""
        self._limit(max_results)
        channel = self.get_channel_details(channel_id)
        if channel is None:
            return []
        uploads = channel.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
        if not uploads:
            return []
        return self._request("playlistItems", {"part": "snippet,contentDetails", "playlistId": uploads, "maxResults": max_results})["items"]

    def get_channel_videos_page(
        self,
        channel_id: str,
        max_results: int = 10,
        page_token: str | None = None,
    ) -> tuple[list[dict[str, Any]], str | None]:
        self._limit(max_results)
        channel = self.get_channel_details(channel_id)
        if channel is None:
            return [], None
        uploads = channel.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
        if not uploads:
            return [], None
        params: dict[str, Any] = {"part": "snippet,contentDetails", "playlistId": uploads, "maxResults": max_results}
        if page_token:
            params["pageToken"] = self._required(page_token)
        data = self._request("playlistItems", params)
        next_token = data.get("nextPageToken") if isinstance(data.get("nextPageToken"), str) else None
        return data["items"], next_token

    def get_playlist_videos_page(
        self,
        playlist_id: str,
        max_results: int = 10,
        page_token: str | None = None,
    ) -> tuple[list[dict[str, Any]], str | None]:
        params: dict[str, Any] = {
            "part": "snippet,contentDetails",
            "playlistId": resolve_playlist_id(playlist_id),
            "maxResults": self._limit(max_results),
        }
        if page_token:
            params["pageToken"] = self._required(page_token)
        data = self._request("playlistItems", params)
        next_token = data.get("nextPageToken") if isinstance(data.get("nextPageToken"), str) else None
        return data["items"], next_token

    def get_playlist_videos(self, playlist_id: str, max_results: int = 50) -> list[dict[str, Any]]:
        remaining = self._limit(max_results, maximum=200)
        next_token: str | None = None
        items: list[dict[str, Any]] = []
        while remaining > 0:
            page_size = min(50, remaining)
            page_items, next_token = self.get_playlist_videos_page(
                playlist_id,
                max_results=page_size,
                page_token=next_token,
            )
            items.extend(page_items)
            remaining -= len(page_items)
            if not next_token or not page_items:
                break
        return items[:max_results]

    @staticmethod
    def _tokenize_text(value: str) -> list[str]:
        tokens = re.findall(r"[a-zA-ZÀ-ÿ0-9][a-zA-ZÀ-ÿ0-9\-_]{2,}", value.lower())
        stop_words = {
            "avec", "pour", "dans", "une", "des", "the", "and", "that", "this", "you",
            "your", "mais", "donc", "est", "sur", "les", "ses", "nos", "notre", "nous",
            "plus", "from", "avec", "video", "youtube", "chaine", "channel",
        }
        return [token for token in tokens if token not in stop_words]

    def analyze_channel(
        self,
        channel_id: str,
        *,
        latest_limit: int = 10,
        popular_limit: int = 10,
    ) -> dict[str, Any]:
        channel = self.get_channel_details(channel_id)
        if channel is None:
            return {"channel": None, "latest_videos": [], "popular_videos": [], "top_keywords": [], "stats": {}}

        normalized_channel_id = str(channel.get("id", ""))
        latest_items, _ = self.get_channel_videos_page(channel_id, max_results=self._limit(latest_limit))
        latest_video_ids = [self._extract_video_id(item) for item in latest_items]
        latest_rows = self._get_videos_by_ids([video_id for video_id in latest_video_ids if video_id])

        popular_search_params = {
            "part": "snippet",
            "type": "video",
            "channelId": normalized_channel_id,
            "order": "viewCount",
            "maxResults": self._limit(popular_limit),
        }
        popular_search = self._request("search", popular_search_params)
        popular_video_ids = [self._extract_video_id(item) for item in popular_search["items"]]
        popular_rows = self._get_videos_by_ids([video_id for video_id in popular_video_ids if video_id])

        keyword_counter: Counter[str] = Counter()
        combined_rows = latest_rows + popular_rows
        for row in combined_rows:
            text = " ".join(
                [
                    str(row.get("title") or ""),
                    str(row.get("description") or ""),
                    " ".join(str(tag) for tag in row.get("tags", [])),
                ]
            )
            keyword_counter.update(self._tokenize_text(text))
        top_keywords = [{"keyword": key, "count": value} for key, value in keyword_counter.most_common(20)]

        channel_stats = channel.get("statistics", {}) if isinstance(channel.get("statistics"), dict) else {}
        latest_views = [int(row["viewCount"]) for row in latest_rows if isinstance(row.get("viewCount"), int)]
        popular_views = [int(row["viewCount"]) for row in popular_rows if isinstance(row.get("viewCount"), int)]
        stats = {
            "subscriberCount": self._safe_int(channel_stats.get("subscriberCount")),
            "videoCount": self._safe_int(channel_stats.get("videoCount")),
            "viewCount": self._safe_int(channel_stats.get("viewCount")),
            "latestAverageViews": (sum(latest_views) / len(latest_views)) if latest_views else None,
            "popularAverageViews": (sum(popular_views) / len(popular_views)) if popular_views else None,
        }
        return {
            "channel": channel,
            "latest_videos": latest_rows,
            "popular_videos": popular_rows,
            "top_keywords": top_keywords,
            "stats": stats,
        }
