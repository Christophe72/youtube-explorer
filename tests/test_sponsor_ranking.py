from analytics.sponsor_ranking import build_sponsor_ranking, top_sponsors

RECORDS = [
    {"video_id": "a", "view_count": 100, "channel_title": "C1", "confiance": 80, "published_at": "2026-01-01T00:00:00Z", "sponsors_potentiels": ["NordVPN", "Raid"]},
    {"video_id": "b", "view_count": 200, "channel_title": "C2", "confiance": 60, "published_at": "2026-02-01T00:00:00Z", "sponsors_potentiels": ["NordVPN"]},
    {"video_id": "c", "view_count": 5000, "channel_title": "C1", "confiance": 90, "published_at": "2026-03-01T00:00:00Z", "sponsors_potentiels": ["Raid", "Raid"]},
    {"video_id": "d", "view_count": 999, "channel_title": "C1", "confiance": 10, "published_at": None, "sponsors_potentiels": []},
    {"video_id": "e", "view_count": None, "channel_title": "C3", "confiance": 50, "published_at": "bad", "sponsors_potentiels": ["Squarespace"]},
]


def test_ranking_by_video_count():
    ranking = build_sponsor_ranking(RECORDS)
    assert ranking["Sponsor"].tolist() == ["Raid", "NordVPN", "Squarespace"]  # egalite 2-2 departagee par vues
    raid = ranking.iloc[0]
    assert raid["Rang"] == 1 and raid["Videos"] == 2 and raid["Vues totales"] == 5100 and raid["Chaines"] == 1
    nord = ranking.iloc[1]
    assert nord["Chaines"] == 2 and nord["Vues moyennes"] == 150 and str(nord["Derniere video"]) == "2026-02-01"


def test_ranking_by_views_and_average():
    assert build_sponsor_ranking(RECORDS, "Vues totales")["Sponsor"].tolist()[0] == "Raid"
    assert build_sponsor_ranking(RECORDS, "Vues moyennes")["Sponsor"].tolist() == ["Raid", "NordVPN", "Squarespace"]


def test_top_sponsors_and_empty():
    assert top_sponsors(RECORDS, 1) == ["Raid"]
    assert top_sponsors(RECORDS, 0) == []
    assert build_sponsor_ranking([]).empty
    assert build_sponsor_ranking([{"sponsors_potentiels": None}]).empty
