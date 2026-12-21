"""Client SponsorBlock pour recuperer les segments sponsorises."""

from __future__ import annotations

from typing import Any

import requests


class SponsorBlockError(Exception):
    """Erreur metier de l'API SponsorBlock."""


class SponsorBlockAPI:
    BASE_URL = "https://sponsor.ajay.app/api/skipSegments"

    def __init__(self, session: requests.Session | None = None, timeout: int = 15) -> None:
        self._session = session if session is not None else requests.Session()
        self._timeout = timeout

    def close(self) -> None:
        self._session.close()

    def get_sponsor_segments(self, video_id: str) -> dict[str, Any]:
        """Retourner les segments de sponsor declares par la communaute."""
        if not isinstance(video_id, str) or not video_id.strip():
            raise ValueError("Identifiant de video invalide.")

        params = {"videoID": video_id.strip(), "categories": '["sponsor"]'}
        try:
            response = self._session.get(self.BASE_URL, params=params, timeout=self._timeout, allow_redirects=False)
        except requests.RequestException:
            raise SponsorBlockError("Erreur reseau vers SponsorBlock. Reessayez plus tard.") from None

        if response.status_code == 404:
            return {
                "segments": [],
                "segment_count": 0,
                "total_duration": 0.0,
                "note": "Aucun segment SponsorBlock disponible.",
            }
        if response.status_code == 429:
            raise SponsorBlockError("Limitation SponsorBlock (HTTP 429). Reessayez plus tard.")
        if response.status_code >= 500:
            raise SponsorBlockError("SponsorBlock indisponible temporairement.")
        if response.status_code != 200:
            raise SponsorBlockError(f"Erreur SponsorBlock (HTTP {response.status_code}).")

        try:
            payload = response.json()
        except ValueError:
            raise SponsorBlockError("Reponse SponsorBlock illisible.") from None

        if not isinstance(payload, list):
            raise SponsorBlockError("Format SponsorBlock inattendu.")

        segments: list[dict[str, float]] = []
        for entry in payload:
            if not isinstance(entry, dict):
                continue
            segment = entry.get("segment")
            if not isinstance(segment, list) or len(segment) != 2:
                continue
            start, end = segment
            try:
                start_f = float(start)
                end_f = float(end)
            except (TypeError, ValueError):
                continue
            if end_f <= start_f:
                continue
            segments.append({"start": start_f, "end": end_f, "duration": round(end_f - start_f, 3)})

        return {
            "segments": segments,
            "segment_count": len(segments),
            "total_duration": round(sum(x["duration"] for x in segments), 3),
            "note": "Les donnees SponsorBlock reposent sur des signalements communautaires.",
        }

