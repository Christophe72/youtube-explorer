"""Filtrage de videos par contenu (titre, description, tags, sponsors...)."""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterable

# Champs de contenu exploitables, avec leur libelle affiche dans l'interface.
CONTENT_FIELDS: dict[str, str] = {
    "title": "Titre",
    "description": "Description",
    "tags": "Tags",
    "sponsors_potentiels": "Sponsors detectes",
    "phrases_detectees": "Phrases sponsor",
}


def normalize_text(value: Any) -> str:
    """Minuscules, sans accents, pour une comparaison tolerante."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple, set)):
        value = " ".join(str(v) for v in value if v is not None)
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return text.casefold()


def parse_terms(raw: str) -> list[str]:
    """Decoupe une saisie en termes : separes par virgules, ou "expression exacte" entre guillemets."""
    if not raw:
        return []
    terms: list[str] = []
    for quoted, plain in re.findall(r'"([^"]+)"|([^,"]+)', raw):
        term = normalize_text((quoted or plain).strip())
        if term and term not in terms:
            terms.append(term)
    return terms


def record_haystack(record: dict[str, Any], fields: Iterable[str]) -> str:
    return " \n ".join(normalize_text(record.get(field)) for field in fields)


def matches_content(
    record: dict[str, Any],
    include_terms: list[str],
    exclude_terms: list[str],
    fields: Iterable[str],
    match_all: bool = False,
) -> bool:
    """Vrai si le contenu de la video correspond aux termes inclus et ne contient aucun terme exclu."""
    fields = list(fields)
    if not fields:
        return True
    haystack = record_haystack(record, fields)
    if any(term in haystack for term in exclude_terms):
        return False
    if not include_terms:
        return True
    hits = (term in haystack for term in include_terms)
    return all(hits) if match_all else any(hits)
