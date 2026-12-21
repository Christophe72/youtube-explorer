"""Réponses HTTP simulées : aucune clé réelle et aucun quota consommé."""

from unittest.mock import Mock

import pytest
import requests

from services.youtube_service import YouTubeError, YouTubeService


@pytest.fixture(autouse=True)
def forbid_network(monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail("Tout accès réseau est interdit pendant les tests.")
    monkeypatch.setattr(requests.Session, "request", blocked)


@pytest.fixture
def client():
    session = Mock(spec=requests.Session)
    session.get.return_value.status_code = 200
    session.get.return_value.json.return_value = {"items": []}
    return YouTubeService("cle-fictive", session), session


def test_connection(client):
    service, session = client
    assert service.test_connection()
    assert service.last_status_code == 200
    service.test_connection()
    assert session.get.call_count == 2
    kwargs = session.get.call_args.kwargs
    assert kwargs["timeout"] == 15
    assert kwargs["allow_redirects"] is False
    assert "key" not in kwargs["params"]
    assert session.get.call_args.args[0].endswith("/videoCategories")


@pytest.mark.parametrize("key", ["", "  "])
def test_missing_key(key):
    with pytest.raises(YouTubeError, match="absente"):
        YouTubeService(key)


@pytest.mark.parametrize("status,reason,message", [
    (400, "keyInvalid", "invalide"), (403, "forbidden", "403"),
    (403, "quotaExceeded", "Quota"), (403, "dailyLimitExceeded", "Quota"),
    (429, "", "Quota"), (500, "backendError", "500"),
    (403, "commentsDisabled", "désactivés"), (401, "", "invalide"),
])
def test_http_errors(client, status, reason, message):
    service, session = client
    session.get.return_value.status_code = status
    session.get.return_value.json.return_value = {"error": {"message": "secret-ne-pas-afficher", "errors": [{"reason": reason}]}}
    with pytest.raises(YouTubeError, match=message) as error:
        service.test_connection()
    assert "secret-ne-pas-afficher" not in str(error.value)
    assert "cle-fictive" not in str(error.value)


def test_modern_invalid_key(client):
    service, session = client
    session.get.return_value.status_code = 400
    session.get.return_value.json.return_value = {"error": {"details": [{"reason": "API_KEY_INVALID"}]}}
    with pytest.raises(YouTubeError, match="invalide"):
        service.test_connection()


def test_malformed_error_response(client):
    service, session = client
    session.get.return_value.status_code = 403
    session.get.return_value.json.return_value = {"error": {"errors": None, "details": [{"reason": []}]}}
    with pytest.raises(YouTubeError, match="403"):
        service.test_connection()


@pytest.mark.parametrize("exception", [requests.ConnectionError, requests.Timeout])
def test_network_error(client, exception):
    service, session = client
    session.get.side_effect = exception("secret-ne-pas-afficher")
    with pytest.raises(YouTubeError, match="réseau") as error:
        service.test_connection()
    assert "secret-ne-pas-afficher" not in str(error.value)
    assert error.value.__suppress_context__


def test_empty_search(client):
    service, session = client
    assert service.search_videos("python") == []
    assert session.get.call_args.kwargs["params"]["q"] == "python"


def test_statistics_and_cache(client):
    service, session = client
    session.get.return_value.json.return_value = {"items": [{"id": "video", "statistics": {"viewCount": "42", "likeCount": "0"}}]}
    video = service.get_video_details("video")
    video["statistics"]["viewCount"] = "999"
    assert service.get_video_statistics("video") == {"viewCount": 42, "likeCount": 0, "commentCount": None}
    assert session.get.call_count == 1


def test_missing_video(client):
    assert client[0].get_video_statistics("missing") is None


def test_json_extraction(client):
    service, session = client
    item = {"id": {"videoId": "abc"}, "snippet": {"title": "Python"}}
    session.get.return_value.json.return_value = {"items": [item]}
    assert service.search_videos("python") == [item]


@pytest.mark.parametrize("data", [[], {}, {"items": None}, {"items": [1]}])
def test_invalid_json_shape(client, data):
    service, session = client
    session.get.return_value.json.return_value = data
    with pytest.raises(YouTubeError, match="JSON"):
        service.test_connection()


def test_invalid_json(client):
    service, session = client
    session.get.return_value.json.side_effect = ValueError("secret")
    with pytest.raises(YouTubeError, match="JSON illisible"):
        service.test_connection()


def test_channel_uploads(client):
    service, session = client
    session.get.return_value.json.side_effect = [
        {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU123"}}}]},
        {"items": [{"contentDetails": {"videoId": "abc"}}]},
    ]
    assert service.get_channel_videos("UC123")[0]["contentDetails"]["videoId"] == "abc"
    assert session.get.call_args.args[0].endswith("/playlistItems")
    assert session.get.call_args.kwargs["params"]["playlistId"] == "UU123"


def test_comments(client):
    service, session = client
    snippet = {"textDisplay": "Bonjour", "authorDisplayName": "Test"}
    session.get.return_value.json.return_value = {"items": [{"snippet": {"topLevelComment": {"snippet": snippet}}}]}
    assert service.get_video_comments("abc") == [snippet]


@pytest.mark.parametrize("limit", [0, 51, True, 1.5])
def test_invalid_limit(client, limit):
    service, session = client
    with pytest.raises(ValueError):
        service.search_videos("python", limit)
    session.get.assert_not_called()


def test_empty_query(client):
    with pytest.raises(ValueError):
        client[0].search_videos(" ")
    client[1].get.assert_not_called()


def test_cache_expiration(client, monkeypatch):
    service, session = client
    monkeypatch.setattr("services.youtube_service.monotonic", lambda: 10)
    service.search_videos("python")
    monkeypatch.setattr("services.youtube_service.monotonic", lambda: 71)
    service.search_videos("python")
    assert session.get.call_count == 2


def test_config_does_not_replace_environment(monkeypatch, tmp_path):
    import config
    path = tmp_path / ".env"
    path.write_text("YOUTUBE_API_KEY=locale-fictive\n", encoding="utf-8")
    monkeypatch.setattr(config, "__file__", str(tmp_path / "config.py"))
    monkeypatch.setenv("YOUTUBE_API_KEY", "environnement-fictif")
    assert config.get_api_key() == "environnement-fictif"
    assert path.read_text(encoding="utf-8") == "YOUTUBE_API_KEY=locale-fictive\n"


def test_cli_without_key(monkeypatch, capsys):
    import main
    monkeypatch.setattr("sys.argv", ["main.py", "--cli"])
    monkeypatch.setattr(main, "get_api_key", lambda: "")
    choices = iter(["9", "2", "0"])
    monkeypatch.setattr("builtins.input", lambda _: next(choices))
    assert main.main() == 0
    output = capsys.readouterr().out
    assert "YOUTUBE EXPLORER" in output
    assert "Clé API absente" in output
    assert "Choix invalide" in output


def test_cli_gui_mode(monkeypatch):
    import types
    import main

    monkeypatch.setattr("sys.argv", ["main.py", "--gui"])
    monkeypatch.setattr(main, "get_api_key", lambda: "")
    fake_gui = types.SimpleNamespace(run_gui=lambda service: 0 if service is None else 1)
    monkeypatch.setattr(main.importlib, "import_module", lambda _: fake_gui)
    assert main.main() == 0


def test_default_mode_is_gui(monkeypatch):
    import types
    import main

    monkeypatch.setattr("sys.argv", ["main.py"])
    monkeypatch.setattr(main, "get_api_key", lambda: "")
    fake_gui = types.SimpleNamespace(run_gui=lambda service: 0 if service is None else 1)
    monkeypatch.setattr(main.importlib, "import_module", lambda _: fake_gui)
    assert main.main() == 0


def test_search_videos_page(client):
    service, session = client
    session.get.return_value.json.return_value = {
        "items": [{"id": {"videoId": "abc"}, "snippet": {"title": "Python"}}],
        "nextPageToken": "NEXT1",
    }
    items, token = service.search_videos_page("python", page_token="PAGE0")
    assert items[0]["id"]["videoId"] == "abc"
    assert token == "NEXT1"
    assert session.get.call_args.kwargs["params"]["pageToken"] == "PAGE0"


def test_comments_page(client):
    service, session = client
    snippet = {"textDisplay": "Bonjour", "authorDisplayName": "Test"}
    session.get.return_value.json.return_value = {
        "items": [{"snippet": {"topLevelComment": {"snippet": snippet}}}],
        "nextPageToken": "NEXT-COMMENTS",
    }
    comments, token = service.get_video_comments_page("abc", page_token="PAGE0")
    assert comments == [snippet]
    assert token == "NEXT-COMMENTS"
    assert session.get.call_args.kwargs["params"]["pageToken"] == "PAGE0"


def test_channel_videos_page(client):
    service, session = client
    session.get.return_value.json.side_effect = [
        {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU123"}}}]},
        {"items": [{"contentDetails": {"videoId": "abc"}}], "nextPageToken": "NEXT-PLAYLIST"},
    ]
    items, token = service.get_channel_videos_page("UC123", page_token="PAGE0")
    assert items[0]["contentDetails"]["videoId"] == "abc"
    assert token == "NEXT-PLAYLIST"
    assert session.get.call_args.kwargs["params"]["pageToken"] == "PAGE0"


def test_search_videos_advanced_page_filters_native_and_local(client):
    service, session = client
    session.get.return_value.json.side_effect = [
        {
            "items": [
                {"id": {"videoId": "v1"}},
                {"id": {"videoId": "v2"}},
            ],
            "nextPageToken": "NEXT",
        },
        {
            "items": [
                {
                    "id": "v1",
                    "snippet": {
                        "title": "Python tutoriel",
                        "description": "Description",
                        "channelTitle": "C1",
                        "channelId": "UC1",
                        "publishedAt": "2025-01-02T10:00:00Z",
                        "tags": ["python"],
                    },
                    "statistics": {"viewCount": "150"},
                    "contentDetails": {"duration": "PT2M"},
                },
                {
                    "id": "v2",
                    "snippet": {
                        "title": "Autre sujet",
                        "description": "Description",
                        "channelTitle": "C2",
                        "channelId": "UC2",
                        "publishedAt": "2025-01-03T10:00:00Z",
                    },
                    "statistics": {"viewCount": "10"},
                    "contentDetails": {"duration": "PT20S"},
                },
            ]
        },
    ]

    rows, token, info = service.search_videos_advanced_page(
        "python",
        max_results=10,
        filters={
            "published_after": "2025-01-01",
            "published_before": "2025-01-31",
            "relevance_language": "fr",
            "region_code": "FR",
            "category_id": "28",
            "order": "date",
            "min_views": 100,
            "min_duration_seconds": 60,
            "keyword": "python",
        },
    )

    assert token == "NEXT"
    assert [row["id"] for row in rows] == ["v1"]
    assert set(info["native"]) >= {"published_after", "published_before", "relevance_language", "region_code", "category_id", "order"}
    assert set(info["local"]) >= {"published_after", "published_before", "min_views", "min_duration_seconds", "keyword"}
    search_call_params = session.get.call_args_list[0].kwargs["params"]
    assert search_call_params["publishedAfter"] == "2025-01-01T00:00:00Z"
    assert search_call_params["publishedBefore"] == "2025-01-31T23:59:59Z"


def test_comments_with_replies_filters_and_like_sort(client):
    service, session = client
    session.get.return_value.json.return_value = {
        "items": [
            {
                "snippet": {
                    "topLevelComment": {
                        "id": "c1",
                        "snippet": {
                            "authorDisplayName": "Alice",
                            "textDisplay": "Super python",
                            "likeCount": 2,
                            "publishedAt": "2025-01-01T10:00:00Z",
                            "updatedAt": "2025-01-01T10:00:00Z",
                        },
                    }
                },
                "replies": {
                    "comments": [
                        {
                            "id": "r1",
                            "snippet": {
                                "authorDisplayName": "Bob",
                                "textDisplay": "python réponse",
                                "likeCount": 8,
                                "publishedAt": "2025-01-02T10:00:00Z",
                                "updatedAt": "2025-01-02T10:00:00Z",
                            },
                        }
                    ]
                },
            }
        ]
    }

    rows, token = service.get_video_comments_with_replies_page(
        "abc",
        keyword="python",
        author="bob",
        sort_by_likes_desc=True,
    )
    assert token is None
    assert len(rows) == 1
    assert rows[0]["commentId"] == "r1"
    assert rows[0]["isReply"] is True


def test_analyze_channel_returns_latest_popular_and_keywords(client):
    service, session = client
    session.get.return_value.json.side_effect = [
        {"items": [{"id": "UC123", "statistics": {"subscriberCount": "500", "videoCount": "10", "viewCount": "9000"}, "contentDetails": {"relatedPlaylists": {"uploads": "UU123"}}}]},  # channel details
        {"items": [{"contentDetails": {"videoId": "v1"}}]},  # latest playlist items
        {"items": [{"id": "v1", "snippet": {"title": "Python data", "description": "analyse python", "channelTitle": "C", "channelId": "UC123", "publishedAt": "2025-01-01T00:00:00Z", "tags": ["python"]}, "statistics": {"viewCount": "100"}, "contentDetails": {"duration": "PT1M"}}]},  # latest video details
        {"items": [{"id": {"videoId": "v2"}}]},  # popular search
        {"items": [{"id": "v2", "snippet": {"title": "Python avancé", "description": "tutoriel data", "channelTitle": "C", "channelId": "UC123", "publishedAt": "2025-01-03T00:00:00Z", "tags": ["data"]}, "statistics": {"viewCount": "300"}, "contentDetails": {"duration": "PT2M"}}]},  # popular details
    ]

    payload = service.analyze_channel("UC123", latest_limit=10, popular_limit=10)
    assert payload["stats"]["subscriberCount"] == 500
    assert len(payload["latest_videos"]) == 1
    assert len(payload["popular_videos"]) == 1
    keywords = [item["keyword"] for item in payload["top_keywords"]]
    assert "python" in keywords
