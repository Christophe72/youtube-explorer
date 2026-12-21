"""Reconnaissance et extraction des ressources YouTube depuis une URL."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import parse_qs, urlparse

ResourceType = Literal["video", "playlist", "channel", "mixed", "unknown"]


@dataclass(slots=True)
class ParsedYouTubeURL:
    """Resultat normalise de l'analyse d'une URL YouTube."""

    raw_url: str
    resource_type: ResourceType
    video_id: str | None = None
    playlist_id: str | None = None
    channel_identifier: str | None = None
    candidates: list[ResourceType] = field(default_factory=list)


class URLParseError(ValueError):
    """Erreur levee quand l'URL ne correspond a aucun format supporte."""


def _normalize_netloc(netloc: str) -> str:
    netloc = netloc.lower().strip()
    if netloc.startswith("www."):
        return netloc[4:]
    return netloc


def _strip_slashes(path: str) -> str:
    return path.strip("/")


def parse_youtube_url(url: str) -> ParsedYouTubeURL:
    """Extraire les identifiants utiles et identifier la ressource cible."""
    if not isinstance(url, str) or not url.strip():
        raise URLParseError("URL invalide : saisissez une URL YouTube non vide.")

    parsed = urlparse(url.strip())
    netloc = _normalize_netloc(parsed.netloc)
    path = _strip_slashes(parsed.path)
    query = parse_qs(parsed.query)

    allowed = {"youtube.com", "m.youtube.com", "youtu.be"}
    if netloc not in allowed:
        raise URLParseError("URL invalide : domaine YouTube non reconnu.")

    # youtu.be/<video_id>
    if netloc == "youtu.be":
        if not path:
            raise URLParseError("URL invalide : identifiant de video manquant.")
        video_id = path.split("/")[0]
        return ParsedYouTubeURL(raw_url=url, resource_type="video", video_id=video_id, candidates=["video"])

    # watch?v=... (eventuellement avec list=...)
    if path == "watch":
        video_id = query.get("v", [None])[0]
        playlist_id = query.get("list", [None])[0]
        if video_id and playlist_id:
            return ParsedYouTubeURL(
                raw_url=url,
                resource_type="mixed",
                video_id=video_id,
                playlist_id=playlist_id,
                candidates=["video", "playlist"],
            )
        if video_id:
            return ParsedYouTubeURL(raw_url=url, resource_type="video", video_id=video_id, candidates=["video"])
        if playlist_id:
            return ParsedYouTubeURL(raw_url=url, resource_type="playlist", playlist_id=playlist_id, candidates=["playlist"])
        raise URLParseError("URL watch invalide : parametre v ou list attendu.")

    # playlist?list=...
    if path == "playlist":
        playlist_id = query.get("list", [None])[0]
        if not playlist_id:
            raise URLParseError("URL playlist invalide : parametre list manquant.")
        return ParsedYouTubeURL(raw_url=url, resource_type="playlist", playlist_id=playlist_id, candidates=["playlist"])

    # shorts/<video_id> ou live/<video_id>
    parts = path.split("/") if path else []
    if len(parts) >= 2 and parts[0] in {"shorts", "live"}:
        return ParsedYouTubeURL(raw_url=url, resource_type="video", video_id=parts[1], candidates=["video"])

    # @handle ou @handle/videos
    if parts and parts[0].startswith("@"):
        handle = parts[0]
        return ParsedYouTubeURL(raw_url=url, resource_type="channel", channel_identifier=handle, candidates=["channel"])

    # channel/UCxxxx
    if len(parts) >= 2 and parts[0] == "channel":
        return ParsedYouTubeURL(raw_url=url, resource_type="channel", channel_identifier=parts[1], candidates=["channel"])

    raise URLParseError("URL YouTube non prise en charge.")


def parse_video_ids_input(raw_value: str) -> list[str]:
    """Parser une liste libre d'identifiants separes par virgule, espace ou retour ligne."""
    if not raw_value.strip():
        return []
    tokens = []
    for chunk in raw_value.replace(",", " ").split():
        value = chunk.strip()
        if value:
            tokens.append(value)
    # Dedup tout en gardant l'ordre.
    return list(dict.fromkeys(tokens))

