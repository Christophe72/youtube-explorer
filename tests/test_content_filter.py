from utils.content_filter import matches_content, normalize_text, parse_terms

RECORD = {
    "title": "Test de la Carte Graphique RTX",
    "description": "Merci à NordVPN de sponsoriser cette vidéo. Code promo inside.",
    "tags": ["gaming", "hardware"],
    "sponsors_potentiels": ["NordVPN"],
}
FIELDS = ["title", "description", "tags"]


def test_normalize_removes_accents_and_case():
    assert normalize_text("Vidéo ÉTÉ") == "video ete"
    assert normalize_text(["A", None, "b"]) == "a b"
    assert normalize_text(None) == ""


def test_parse_terms_commas_and_quotes():
    assert parse_terms('vpn, Gaming ,"carte graphique", vpn') == ["vpn", "gaming", "carte graphique"]
    assert parse_terms("") == []


def test_include_any_and_all():
    assert matches_content(RECORD, ["vpn", "cuisine"], [], FIELDS)
    assert not matches_content(RECORD, ["vpn", "cuisine"], [], FIELDS, match_all=True)
    assert matches_content(RECORD, ["carte graphique", "gaming"], [], FIELDS, match_all=True)


def test_accent_insensitive_match():
    assert matches_content(RECORD, parse_terms("video"), [], FIELDS)


def test_exclude_terms():
    assert not matches_content(RECORD, ["vpn"], ["hardware"], FIELDS)
    assert matches_content(RECORD, [], ["cuisine"], FIELDS)


def test_fields_restriction():
    assert not matches_content(RECORD, ["vpn"], [], ["title"])
    assert matches_content(RECORD, ["nordvpn"], [], ["sponsors_potentiels"])


def test_missing_fields_are_tolerated():
    assert not matches_content({"title": None}, ["vpn"], [], FIELDS)
