"""Tests du parseur d'URL YouTube."""

import pytest

from utils.url_parser import URLParseError, parse_video_ids_input, parse_youtube_url


def test_parse_watch_video():
    parsed = parse_youtube_url("https://www.youtube.com/watch?v=abc123")
    assert parsed.resource_type == "video"
    assert parsed.video_id == "abc123"


def test_parse_watch_mixed():
    parsed = parse_youtube_url("https://www.youtube.com/watch?v=abc123&list=PL001")
    assert parsed.resource_type == "mixed"
    assert parsed.video_id == "abc123"
    assert parsed.playlist_id == "PL001"
    assert parsed.candidates == ["video", "playlist"]


def test_parse_shorts():
    parsed = parse_youtube_url("https://www.youtube.com/shorts/abc123")
    assert parsed.resource_type == "video"
    assert parsed.video_id == "abc123"


def test_parse_channel_handle():
    parsed = parse_youtube_url("https://www.youtube.com/@NomChaine/videos")
    assert parsed.resource_type == "channel"
    assert parsed.channel_identifier == "@NomChaine"


def test_parse_invalid_url():
    with pytest.raises(URLParseError):
        parse_youtube_url("https://example.com/watch?v=abc")


def test_parse_video_ids_input_dedup():
    ids = parse_video_ids_input("abc, def\nabc ghi")
    assert ids == ["abc", "def", "ghi"]
