"""Utilitaires de conversion de durees YouTube ISO 8601."""

from __future__ import annotations

import re

_ISO_DURATION_PATTERN = re.compile(
    r"^P"
    r"(?:(?P<days>\d+)D)?"
    r"(?:T"
    r"(?:(?P<hours>\d+)H)?"
    r"(?:(?P<minutes>\d+)M)?"
    r"(?:(?P<seconds>\d+)S)?"
    r")?$"
)


def iso8601_to_seconds(value: str | None) -> int | None:
    """Convertir une duree YouTube (ex: PT1H02M03S) en secondes."""
    if not value:
        return None
    match = _ISO_DURATION_PATTERN.match(value)
    if not match:
        return None

    days = int(match.group("days") or 0)
    hours = int(match.group("hours") or 0)
    minutes = int(match.group("minutes") or 0)
    seconds = int(match.group("seconds") or 0)
    return days * 86400 + hours * 3600 + minutes * 60 + seconds

