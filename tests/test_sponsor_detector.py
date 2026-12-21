"""Tests de detection de sponsors."""

from pathlib import Path

from services.sponsor_detector import SponsorDetector


def test_detect_explicit_partnership(tmp_path: Path):
    sponsors_file = tmp_path / "sponsors.json"
    sponsors_file.write_text('["NordVPN", "Hostinger"]', encoding="utf-8")

    detector = SponsorDetector(sponsors_file)
    result = detector.analyze_description(
        "Video sponsorisee par NordVPN. Code promo TEST2026 sur https://nordvpn.com/test",
        declared_paid_promotion=True,
    )

    assert "NordVPN" in result["sponsors_potentiels"]
    assert result["partenariat_explicite"] is True
    assert result["confiance"] >= 80
    assert "nordvpn.com" in result["domaines"]
    assert "TEST2026" in result["codes_promo"]


def test_detect_weak_mention(tmp_path: Path):
    sponsors_file = tmp_path / "sponsors.json"
    sponsors_file.write_text('["Skillshare"]', encoding="utf-8")

    detector = SponsorDetector(sponsors_file)
    result = detector.analyze_description("Je regarde Skillshare de temps en temps.")

    assert result["sponsor_confirme"] is False
    assert result["confiance"] < 80


def test_description_without_sponsor_signals(tmp_path: Path):
    sponsors_file = tmp_path / "sponsors.json"
    sponsors_file.write_text('["NordVPN"]', encoding="utf-8")
    detector = SponsorDetector(sponsors_file)

    result = detector.analyze_description("Aujourd'hui on parle de Python et de tests unitaires.")

    assert result["sponsors_potentiels"] == []
    assert result["liens_commerciaux"] == []
    assert result["liens_affiliation"] == []
    assert result["affiliation_detectee"] is False
    assert result["partenariat_explicite"] is False
    assert result["sponsor_confirme"] is False
    assert result["verdict"] == "indices faibles"


def test_empty_description(tmp_path: Path):
    sponsors_file = tmp_path / "sponsors.json"
    sponsors_file.write_text('["NordVPN"]', encoding="utf-8")
    detector = SponsorDetector(sponsors_file)

    result = detector.analyze_description("")

    assert result["sponsors_potentiels"] == []
    assert result["liens_commerciaux"] == []
    assert result["liens_affiliation"] == []
    assert result["affiliation_detectee"] is False
    assert result["confiance"] == 0


def test_affiliate_link_detection_without_automatic_confirmation(tmp_path: Path):
    sponsors_file = tmp_path / "sponsors.json"
    sponsors_file.write_text("[]", encoding="utf-8")
    detector = SponsorDetector(sponsors_file)

    result = detector.analyze_description("Lien utile: https://example.com/product?ref=creator123&utm_source=youtube")

    assert result["liens_commerciaux"] == ["https://example.com/product?ref=creator123&utm_source=youtube"]
    assert result["liens_affiliation"] == ["https://example.com/product?ref=creator123&utm_source=youtube"]
    assert result["affiliation_detectee"] is True
    assert result["sponsor_confirme"] is False
    assert result["partenariat_explicite"] is False


def test_multiple_potential_sponsors(tmp_path: Path):
    sponsors_file = tmp_path / "sponsors.json"
    sponsors_file.write_text('["NordVPN", "Hostinger"]', encoding="utf-8")
    detector = SponsorDetector(sponsors_file)

    result = detector.analyze_description(
        "Cette video est en partenariat avec NordVPN et Hostinger. Code promo SAVE30."
    )

    assert "NordVPN" in result["sponsors_potentiels"]
    assert "Hostinger" in result["sponsors_potentiels"]
    assert result["partenariat_explicite"] is True


def test_invalid_url_ignored(tmp_path: Path):
    sponsors_file = tmp_path / "sponsors.json"
    sponsors_file.write_text("[]", encoding="utf-8")
    detector = SponsorDetector(sponsors_file)

    result = detector.analyze_description("Lien casse: https:///promo")

    assert result["liens_commerciaux"] == []
    assert result["liens_affiliation"] == []
    assert result["domaines"] == []
    assert result["affiliation_detectee"] is False


def test_streamlit_expected_fields_present(tmp_path: Path):
    sponsors_file = tmp_path / "sponsors.json"
    sponsors_file.write_text('["NordVPN"]', encoding="utf-8")
    detector = SponsorDetector(sponsors_file)

    result = detector.analyze_description("Sponsorise par NordVPN. https://nordvpn.com?tag=abc")

    expected_fields = {
        "sponsors_potentiels",
        "marques_connues_detectees",
        "liens_commerciaux",
        "liens_affiliation",
        "affiliation_detectee",
        "domaines",
        "codes_promo",
        "phrases_detectees",
        "partenariat_explicite",
        "confiance",
        "verdict",
        "sponsor_confirme",
        "avertissement",
    }
    assert expected_fields.issubset(result.keys())


# --- Cas realistes (descriptions FR/EN avec accents, tournures courantes, faux positifs) ---

import pytest

BRANDS = '["NordVPN", "Hostinger", "Squarespace", "Brilliant", "Manscaped", "Trade Republic"]'

SPONSORED = [
    "Cette vidéo est sponsorisée par NordVPN ! -60% avec le code LEON sur https://nordvpn.com/leon",
    "Merci à notre partenaire Hostinger. Utilisez le code promo TECH10.",
    "This video is sponsored by Squarespace. Go to squarespace.com/mkbhd for 10% off",
    "Thanks to Ridge for sponsoring this video! Use code TECH at ridge.com/tech",
    "Get Brilliant: https://brilliant.org/veritasium — first 200 get 20% off",
    "Vidéo réalisée en collaboration commerciale avec Samsung.",
    "Merci à Raid Shadow Legends de sponsoriser cette vidéo. Lien : https://bit.ly/raid-xyz",
    "Ce contenu contient une promotion payante. Partenaire : Dashlane https://www.dashlane.com/leo",
    "Sponsorisé par Trade Republic",
    "Check out Manscaped: use code BEARD20 for 20% off + free shipping at manscaped.com",
]

NOT_SPONSORED = [
    "What a brilliant idea, check the code source here",
    "Le code complet est sur GitHub : https://github.com/user/repo",
    "Merci d'avoir regardé ! Abonnez-vous et activez la cloche.",
    "Mon Instagram : https://instagram.com/moi — Twitter : https://twitter.com/moi",
    "We had a brilliant time in Paris, then fresh pasta for dinner.",
    "Discord du serveur : https://discord.gg/abc?ref=youtube",
    "Cette vidéo n'est pas sponsorisée par qui que ce soit.",
]


@pytest.fixture
def realistic_detector(tmp_path: Path) -> SponsorDetector:
    sponsors_file = tmp_path / "sponsors.json"
    sponsors_file.write_text(BRANDS, encoding="utf-8")
    return SponsorDetector(sponsors_file)


@pytest.mark.parametrize("text", SPONSORED)
def test_realistic_sponsored_descriptions(realistic_detector: SponsorDetector, text: str):
    result = realistic_detector.analyze_description(text)
    assert result["confiance"] >= 50, result["justification"]


@pytest.mark.parametrize("text", NOT_SPONSORED)
def test_realistic_non_sponsored_descriptions(realistic_detector: SponsorDetector, text: str):
    result = realistic_detector.analyze_description(text)
    assert result["confiance"] < 50, result["justification"]
    assert result["sponsor_confirme"] is False


def test_accented_french_phrase_is_explicit(realistic_detector: SponsorDetector):
    result = realistic_detector.analyze_description("Vidéo sponsorisée par Hostinger")
    assert result["partenariat_explicite"] is True
    assert "Hostinger" in result["sponsors_potentiels"]


def test_thanks_for_sponsoring_extracts_partner(realistic_detector: SponsorDetector):
    result = realistic_detector.analyze_description("Thanks to @DJIEnterprise for sponsoring this video!")
    assert "DJIEnterprise" in result["sponsors_potentiels"]


def test_lowercase_word_is_not_brand_or_code(realistic_detector: SponsorDetector):
    result = realistic_detector.analyze_description("a brilliant code source")
    assert result["sponsors_potentiels"] == []
    assert result["codes_promo"] == []


def test_declared_paid_promotion_alone_is_probable(realistic_detector: SponsorDetector):
    result = realistic_detector.analyze_description("", declared_paid_promotion=True)
    assert result["confiance"] >= 50
    assert result["partenariat_explicite"] is True


def test_sponsorblock_segments_raise_confidence(realistic_detector: SponsorDetector):
    without = realistic_detector.analyze_description("Code promo SAVE20")
    with_sb = realistic_detector.analyze_description("Code promo SAVE20", sponsorblock_segment_count=2)
    assert with_sb["confiance"] >= without["confiance"] + 40
    assert with_sb["confiance"] >= 50


def test_affiliate_shortener_is_commercial_not_confirmed(realistic_detector: SponsorDetector):
    result = realistic_detector.analyze_description("Lien affilié Amazon : https://amzn.to/3xYz123")
    assert result["affiliation_detectee"] is True
    assert result["verdict"] == "mention commerciale possible"
    assert result["sponsor_confirme"] is False


def test_default_sponsors_file_independent_of_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.chdir(tmp_path)
    assert SponsorDetector().known_brands
