"""Resolution unifiee des entrees YouTube (URL complete ou identifiant brut)."""

from __future__ import annotations

from dataclasses import dataclass

from utils.url_parser import URLParseError, parse_youtube_url


@dataclass(slots=True)
class ResolvedResource:
    """Resultat normalise pour les appels service."""

    resource_type: str
    video_id: str | None = None
    playlist_id: str | None = None
    channel_identifier: str | None = None


def _required(value: str, *, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} invalide : valeur non vide attendue.")
    return value.strip()


def _is_url(value: str) -> bool:
    lowered = value.lower()
    return lowered.startswith("http://") or lowered.startswith("https://")


def parse_input_resource(value: str) -> ResolvedResource:
    """Resoudre automatiquement URL YouTube ou identifiant direct."""
    raw = _required(value, label="Entree")

    if _is_url(raw):
        try:
            parsed = parse_youtube_url(raw)
        except URLParseError as error:
            raise ValueError(str(error)) from None
        return ResolvedResource(
            resource_type=parsed.resource_type,
            video_id=parsed.video_id,
            playlist_id=parsed.playlist_id,
            channel_identifier=parsed.channel_identifier,
        )

    if raw.startswith("@") or raw.startswith("UC"):
        return ResolvedResource(resource_type="channel", channel_identifier=raw)

    if raw.startswith(("PL", "UU", "LL", "RD", "OL")) and len(raw) >= 10:
        return ResolvedResource(resource_type="playlist", playlist_id=raw)

    return ResolvedResource(resource_type="video", video_id=raw)


def resolve_video_id(value: str) -> str:
    resolved = parse_input_resource(value)
    if resolved.resource_type == "mixed" and resolved.video_id:
        return resolved.video_id
    if resolved.resource_type == "video" and resolved.video_id:
        return resolved.video_id
    raise ValueError("Entree invalide : identifiant ou URL de video attendu.")


def resolve_playlist_id(value: str) -> str:
    resolved = parse_input_resource(value)
    if resolved.resource_type == "mixed" and resolved.playlist_id:
        return resolved.playlist_id
    if resolved.resource_type == "playlist" and resolved.playlist_id:
        return resolved.playlist_id
    raise ValueError("Entree invalide : identifiant ou URL de playlist attendu.")


def resolve_channel_identifier(value: str) -> str:
    raw = _required(value, label="Entree")
    resolved = parse_input_resource(raw)
    if resolved.resource_type == "channel" and resolved.channel_identifier:
        return resolved.channel_identifier
    if not _is_url(raw) and resolved.resource_type == "video":
        # Compatibilite: certains identifiants de chaine bruts ne commencent ni par UC ni par @.
        return raw
    raise ValueError("Entree invalide : identifiant, @handle ou URL de chaine attendu.")


