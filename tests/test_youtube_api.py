"""Tests du client YouTubeAPI avec reponses mockees."""

from unittest.mock import Mock

import requests

from services.youtube_api import YouTubeAPI


def _build_client() -> tuple[YouTubeAPI, Mock]:
    session = Mock(spec=requests.Session)
    client = YouTubeAPI("cle-fictive", session=session, retry_backoff=0)
    return client, session


def test_get_channel_videos_with_pagination():
    api, session = _build_client()

    session.get.return_value.status_code = 200
    session.get.return_value.json.side_effect = [
        {"items": [{"id": "UC123"}]},
        {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU123"}}}]},
        {
            "items": [
                {"contentDetails": {"videoId": "v1"}},
                {"contentDetails": {"videoId": "v2"}},
            ],
            "nextPageToken": "NEXT",
        },
        {
            "items": [{"contentDetails": {"videoId": "v3"}}],
        },
        {
            "items": [
                {"id": "v1", "snippet": {"title": "T1", "description": "D1", "channelTitle": "C1", "publishedAt": "2025-01-01T00:00:00Z"}, "statistics": {"viewCount": "10"}, "contentDetails": {"duration": "PT1M"}},
                {"id": "v2", "snippet": {"title": "T2", "description": "D2", "channelTitle": "C1", "publishedAt": "2025-01-02T00:00:00Z"}, "statistics": {"viewCount": "20"}, "contentDetails": {"duration": "PT2M"}},
                {"id": "v3", "snippet": {"title": "T3", "description": "D3", "channelTitle": "C1", "publishedAt": "2025-01-03T00:00:00Z"}, "statistics": {"viewCount": "30"}, "contentDetails": {"duration": "PT3M"}},
            ]
        },
    ]

    videos = api.get_channel_videos("@maChaine")

    assert len(videos) == 3
    assert videos[0]["video_id"] == "v1"
    assert session.get.call_count == 5


def test_get_multiple_video_details_dedup():
    api, session = _build_client()
    session.get.return_value.status_code = 200
    session.get.return_value.json.return_value = {
        "items": [
            {"id": "v1", "snippet": {"title": "T1"}, "statistics": {}, "contentDetails": {}},
            {"id": "v2", "snippet": {"title": "T2"}, "statistics": {}, "contentDetails": {}},
        ]
    }

    videos = api.get_multiple_video_details(["v1", "v2", "v1"])

    assert len(videos) == 2
    ids_param = session.get.call_args.kwargs["params"]["id"]
    assert ids_param == "v1,v2"

