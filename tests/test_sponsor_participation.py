from analytics.sponsor_participation import build_participation_table
from discovery_tab import build_query, collect_sample

RECORDS = [
    {"video_id": "a", "channel_id": "c1", "view_count": 100, "confiance": 80, "sponsors_potentiels": ["NordVPN"]},
    {"video_id": "b", "channel_id": "c2", "view_count": 300, "confiance": 70, "sponsors_potentiels": ["NordVPN", "Raid"]},
    {"video_id": "c", "channel_id": "c2", "view_count": 9000, "confiance": 90, "sponsors_potentiels": ["Raid"]},
    {"video_id": "d", "channel_id": "c3", "view_count": 50, "confiance": 20, "sponsors_potentiels": ["Squarespace"]},
    {"video_id": "e", "channel_id": "c4", "view_count": None, "confiance": 0, "sponsors_potentiels": []},
]


def test_participation_rates():
    table = build_participation_table(RECORDS)
    nord = table[table["Sponsor"] == "NordVPN"].iloc[0]
    assert nord["Videos"] == 2 and nord["Taux videos (%)"] == 40.0
    assert nord["Chaines"] == 2 and nord["Taux chaines (%)"] == 50.0
    raid = table[table["Sponsor"] == "Raid"].iloc[0]
    assert raid["Chaines"] == 1 and raid["Taux chaines (%)"] == 25.0 and raid["Vues totales"] == 9300
    assert table["Rang"].tolist() == [1, 2, 3]
    assert table.iloc[0]["Sponsor"] == "NordVPN"  # egalite 40 % departagee par le nombre de chaines


def test_filters_and_criteria():
    table = build_participation_table(RECORDS, min_confidence=50)
    assert "Squarespace" not in table["Sponsor"].tolist()
    assert build_participation_table(RECORDS, min_channels=2)["Sponsor"].tolist() == ["NordVPN"]
    assert build_participation_table(RECORDS, criterion="Vues totales").iloc[0]["Sponsor"] == "Raid"
    assert build_participation_table([]).empty


def test_build_query():
    assert build_query(" tech ", False) == "tech"
    assert build_query("tech", True).startswith("tech sponsor")
    assert build_query("", False) == ""


class FakeService:
    def __init__(self):
        self.calls = 0

    def search_videos_advanced_page(self, query, *, max_results, page_token, filters):
        self.calls += 1
        if page_token is None:
            return [{"id": "a"}, {"id": "b"}], "next", {}
        return [{"id": "b"}, {"id": "c"}], None, {}


def test_collect_sample_dedupes_and_stops():
    service = FakeService()
    rows = collect_sample(service, "q", pages=5, filters={})
    assert [r["id"] for r in rows] == ["a", "b", "c"]
    assert service.calls == 2
