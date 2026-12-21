"""Detection heuristique de sponsors dans les descriptions YouTube."""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlparse

DEFAULT_SPONSORS_FILE = Path(__file__).resolve().parent.parent / "data" / "sponsors.json"

# Les motifs s'appliquent au texte sans accents (voir _strip_accents), insensibles a la casse.
# Mentions explicites d'un partenariat remunere.
EXPLICIT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (label, re.compile(pattern, re.IGNORECASE))
    for label, pattern in [
        ("sponsorise par", r"\bsponsoris(?:e|ee|es|ees)\s+par\b"),
        ("de sponsoriser", r"\bde\s+sponsoriser\b"),
        ("avoir sponsorise", r"\bavoir\s+sponsoris(?:e|ee)\b"),
        ("qui sponsorise", r"\bqui\s+sponsoris(?:e|ent)\s+(?:cette|la|ma|notre)\s+video\b"),
        ("contenu sponsorise", r"\b(?:contenu|video)\s+sponsoris(?:e|ee)\b"),
        ("en partenariat avec", r"\ben\s+partenariat\s+avec\b"),
        ("partenariat commercial", r"\bpartenariat\s+(?:commercial|remunere)\b"),
        ("collaboration commerciale", r"\bcollaboration\s+commerciale\b"),
        ("promotion payante", r"\bpromotion\s+payante\b"),
        ("placement de produit", r"\bplacement\s+(?:de\s+)?produits?\b"),
        ("merci a notre partenaire", r"\bmerci\s+a\s+(?:notre|nos|mon|mes)\s+partenaires?\b"),
        ("sponsored by", r"\bsponsored\s+by\b"),
        ("for sponsoring", r"\bfor\s+sponsoring\b"),
        ("paid promotion", r"\bpaid\s+promotion\b"),
        ("paid partnership", r"\bpaid\s+partnership\b"),
        ("in partnership with", r"\bin\s+partnership\s+with\b"),
        ("brought to you by", r"\bbrought\s+to\s+you\s+by\b"),
        ("today's sponsor", r"\b(?:today'?s|this\s+video'?s|our)\s+sponsor\b"),
        ("sponsor :", r"\bsponsors?\s*:"),
        ("partenaire :", r"\b(?:partenaire|partner)\s*:"),
    ]
]

# Indices commerciaux qui ne prouvent pas un partenariat a eux seuls.
COMMERCIAL_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (label, re.compile(pattern, re.IGNORECASE))
    for label, pattern in [
        ("code promo", r"\b(?:code\s+promo|promo\s+code|discount\s+code|coupon\s+code|code\s+de\s+reduction)\b"),
        ("lien affilie", r"\bliens?\s+affilies?\b|\baffiliate\s+links?\b|\blien\s+d'affiliation\b"),
        ("reduction", r"\b\d{1,3}\s?%\s+(?:off|de\s+reduction|de\s+remise)\b|\b-\d{1,3}\s?%"),
        ("offre exclusive", r"\boffre\s+exclusive\b|\bexclusive\s+(?:offer|deal)\b"),
    ]
]

# Une negation juste avant la mention annule le signal ("cette video n'est pas sponsorisee").
NEGATION_PATTERN = re.compile(r"\b(?:pas|non|jamais|aucun|aucune|not|never|no|isn't|wasn't)\b[^.!?\n]{0,15}$", re.IGNORECASE)

URL_PATTERN = re.compile(r"https?://[^\s)\]>\"']+", re.IGNORECASE)
AFFILIATE_QUERY_KEYS = (
    "aff",
    "affiliate",
    "affid",
    "aff_id",
    "affcode",
    "ref",
    "refid",
    "ref_id",
    "tag",
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
)
# Valeurs de suivi generiques qui ne designent pas un affilie.
GENERIC_TRACKING_VALUES = {"youtube", "yt", "share", "shared", "social", "video", "description", "desc"}
# Raccourcisseurs dedies a l'affiliation.
AFFILIATE_DOMAINS = {"amzn.to", "amzn.eu", "geni.us", "howl.me", "go.magik.ly", "shareasale.com", "awin1.com", "tidd.ly"}

# Le mot-cle declencheur est insensible a la casse, le code doit etre ecrit en majuscules.
CODE_PATTERN = re.compile(
    r"(?i:\b(?:code\s+promo|promo\s+code|discount\s+code|coupon(?:\s+code)?|use\s+(?:the\s+)?code|utilise[zr]?\s+(?:le\s+)?code|avec\s+(?:le\s+)?code|code))"
    r"\s*[:\-]?\s*[\"'«]?\s*([A-Z0-9][A-Z0-9_\-]{2,19})\b"
)

_NAME = r"@?[A-Z0-9][\w&'\-]*(?:\s+[A-Z0-9][\w&'\-]*){0,3}"
PARTNER_PATTERNS = [
    # "sponsorise par X", "sponsored by X", "Partenaire : X"...
    re.compile(
        r"(?i:sponsoris\w*\s+par|en\s+partenariat\s+avec|sponsored\s+by|in\s+partnership\s+with|brought\s+to\s+you\s+by"
        r"|collaboration\s+commerciale\s+avec|merci\s+a\s+(?:notre|nos)\s+partenaires?|partenaire\s*:|partner\s*:|sponsors?\s*:)"
        rf"\s+({_NAME})"
    ),
    # "Thanks to X for sponsoring", "Merci a X de sponsoriser"...
    re.compile(
        rf"(?i:thanks\s+to|thank\s+you\s+to|merci\s+a)\s+({_NAME})\s+"
        r"(?i:for\s+sponsoring|de\s+sponsoriser|pour\s+(?:avoir\s+)?sponsoris\w*|qui\s+sponsoris\w*)"
    ),
]


def _strip_accents(value: str) -> str:
    """Retirer les accents et normaliser espaces/apostrophes, en gardant la casse."""
    value = value.replace("\u00a0", " ").replace("\u2019", "'").replace("\u2018", "'")
    decomposed = unicodedata.normalize("NFKD", value)
    return "".join(char for char in decomposed if not unicodedata.combining(char))


class SponsorDetector:
    """Detecteur base sur des regles explicables et un score de confiance."""

    def __init__(self, sponsors_file: str | Path = DEFAULT_SPONSORS_FILE) -> None:
        self.sponsors_file = Path(sponsors_file)
        self.known_brands = self._load_known_brands()

    def _load_known_brands(self) -> list[str]:
        if not self.sponsors_file.exists():
            return []
        try:
            data = json.loads(self.sponsors_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return []
        if not isinstance(data, list):
            return []
        return [str(item).strip() for item in data if str(item).strip()]

    @staticmethod
    def _extract_domains(links: list[str]) -> list[str]:
        domains = []
        for link in links:
            parsed = urlparse(link)
            domain = parsed.netloc.lower().strip()
            if domain.startswith("www."):
                domain = domain[4:]
            if domain:
                domains.append(domain)
        return list(dict.fromkeys(domains))

    @staticmethod
    def _extract_valid_links(text: str) -> list[str]:
        links: list[str] = []
        for raw in URL_PATTERN.findall(text):
            candidate = raw.strip(".,;:!?)]}>\"'")
            parsed = urlparse(candidate)
            if parsed.scheme.lower() not in {"http", "https"}:
                continue
            if not parsed.netloc.strip():
                continue
            links.append(candidate)
        return list(dict.fromkeys(links))

    @staticmethod
    def _extract_affiliate_links(links: list[str]) -> list[str]:
        affiliate_links: list[str] = []
        for link in links:
            parsed = urlparse(link)
            domain = parsed.netloc.lower().removeprefix("www.")
            query_pairs = parse_qsl(parsed.query, keep_blank_values=False)
            meaningful_keys = {
                key.lower()
                for key, value in query_pairs
                if value.strip().lower() not in GENERIC_TRACKING_VALUES
            }
            has_affiliate_query = any(
                key in meaningful_keys or any(existing.startswith(key + "_") for existing in meaningful_keys)
                for key in AFFILIATE_QUERY_KEYS
            )
            path = parsed.path.lower()
            has_affiliate_path = "/ref/" in path or "/ref=" in path
            if has_affiliate_query or has_affiliate_path or domain in AFFILIATE_DOMAINS:
                affiliate_links.append(link)
        return list(dict.fromkeys(affiliate_links))

    @staticmethod
    def _normalize_text(value: str) -> str:
        return _strip_accents(value)

    @staticmethod
    def _match_patterns(text: str, patterns: list[tuple[str, re.Pattern[str]]], *, check_negation: bool) -> list[str]:
        matched: list[str] = []
        for label, pattern in patterns:
            for match in pattern.finditer(text):
                if check_negation and NEGATION_PATTERN.search(text[max(0, match.start() - 30) : match.start()]):
                    continue
                matched.append(label)
                break
        return matched

    def _find_brands(self, text: str, domains: list[str]) -> tuple[list[str], list[str]]:
        """Retourner (marques citees, marques citees avec un lien vers leur domaine)."""
        found: list[str] = []
        with_link: list[str] = []
        for brand in self.known_brands:
            # Respect de la casse et mot entier : "brilliant" (adjectif) n'est pas "Brilliant".
            in_text = re.search(rf"(?<![\w]){re.escape(brand)}(?![\w])", text) is not None
            compact = re.sub(r"[^a-z0-9]", "", brand.lower())
            in_domain = bool(compact) and any(compact in domain.replace("-", "") for domain in domains)
            if in_text or in_domain:
                found.append(brand)
            if in_text and in_domain:
                with_link.append(brand)
        return found, with_link

    def analyze_description(
        self,
        description: str,
        *,
        declared_paid_promotion: bool | None = None,
        sponsorblock_segment_count: int | None = None,
    ) -> dict[str, Any]:
        """Analyser un texte et retourner les signaux de partenariat.

        `declared_paid_promotion` : declaration officielle YouTube (hasPaidProductPlacement).
        `sponsorblock_segment_count` : nombre de segments sponsor signales sur SponsorBlock.
        """
        text = self._normalize_text(description or "")

        explicit_phrases = self._match_patterns(text, EXPLICIT_PATTERNS, check_negation=True)
        commercial_phrases = self._match_patterns(text, COMMERCIAL_PATTERNS, check_negation=False)
        matched_phrases = explicit_phrases + commercial_phrases

        links = self._extract_valid_links(text)
        affiliate_links = self._extract_affiliate_links(links)
        affiliation_detected = bool(affiliate_links)
        domains = self._extract_domains(links)
        promo_codes = list(dict.fromkeys(match.group(1).upper() for match in CODE_PATTERN.finditer(text)))

        explicit_partners: list[str] = []
        if explicit_phrases:
            for pattern in PARTNER_PATTERNS:
                for match in pattern.finditer(text):
                    candidate = match.group(1).strip(" .,:;!?").lstrip("@")
                    if candidate:
                        explicit_partners.append(candidate)

        brands_found, brands_with_link = self._find_brands(text, domains)
        potential_sponsors = list(dict.fromkeys(explicit_partners + brands_found))

        declared = declared_paid_promotion is True
        sponsorblock_count = sponsorblock_segment_count if isinstance(sponsorblock_segment_count, int) else 0
        explicit = bool(explicit_phrases) or declared

        confidence = 0
        justification: list[str] = []
        if declared:
            confidence += 60
            justification.append("promotion payante declaree a YouTube")
        if explicit_phrases:
            confidence += 50 + min((len(explicit_phrases) - 1) * 10, 20)
            justification.append("mention explicite : " + ", ".join(explicit_phrases))
        if sponsorblock_count > 0:
            confidence += 40
            justification.append(f"{sponsorblock_count} segment(s) sponsor sur SponsorBlock")
        if explicit_partners:
            confidence += 15
            justification.append("partenaire nomme : " + ", ".join(dict.fromkeys(explicit_partners)))
        if brands_found:
            confidence += min(15 + (len(brands_found) - 1) * 5, 25)
            justification.append("marque connue : " + ", ".join(brands_found))
        if brands_with_link:
            confidence += 15
            justification.append("lien vers le site de la marque")
        if promo_codes:
            confidence += 20
            justification.append("code promo : " + ", ".join(promo_codes))
        if commercial_phrases:
            confidence += min(len(commercial_phrases) * 15, 30)
            justification.append("indice commercial : " + ", ".join(commercial_phrases))
        if affiliation_detected:
            confidence += 20
            justification.append("lien d'affiliation")
        if links:
            confidence += 5
        confidence = min(confidence, 100)

        if explicit and confidence >= 80:
            verdict = "partenariat probable explicite"
        elif confidence >= 50:
            verdict = "partenariat probable"
        elif confidence >= 25:
            verdict = "mention commerciale possible"
        else:
            verdict = "indices faibles"

        return {
            "sponsors_potentiels": potential_sponsors,
            "marques_connues_detectees": brands_found,
            "liens_commerciaux": links,
            "liens_affiliation": affiliate_links,
            "affiliation_detectee": affiliation_detected,
            "domaines": domains,
            "codes_promo": promo_codes,
            "phrases_detectees": matched_phrases,
            "partenariat_explicite": explicit,
            "confiance": confidence,
            "verdict": verdict,
            "sponsor_confirme": explicit and confidence >= 80,
            "justification": justification,
            "avertissement": "Une detection faible ou moyenne ne constitue pas une confirmation de sponsor.",
        }
