"""Tests de resolution URL/identifiant YouTube."""

import pytest

from services.input_resolver import (
    parse_input_resource,
    resolve_channel_identifier,
    resolve_playlist_id,
    resolve_video_id,
)


def test_parse_input_resource_video_url():
    resolved = parse_input_resource("https://www.youtube.com/watch?v=abc123")
    assert resolved.resource_type == "video"
    assert resolved.video_id == "abc123"


def test_parse_input_resource_playlist_id():
    resolved = parse_input_resource("PL1234567890")
    assert resolved.resource_type == "playlist"
    assert resolved.playlist_id == "PL1234567890"


def test_resolve_video_id_from_short_url():
    assert resolve_video_id("https://youtu.be/abc123") == "abc123"


def test_resolve_channel_identifier_from_handle_url():
    assert resolve_channel_identifier("https://www.youtube.com/@NomChaine/videos") == "@NomChaine"


def test_resolve_playlist_id_from_mixed_url():
    value = "https://www.youtube.com/watch?v=abc123&list=PL001"
    assert resolve_playlist_id(value) == "PL001"


def test_resolve_channel_identifier_rejects_video_url():
    with pytest.raises(ValueError):
        resolve_channel_identifier("https://www.youtube.com/watch?v=abc123")


def test_resolve_channel_identifier_keeps_raw_value_for_compatibility():
    assert resolve_channel_identifier("abc123") == "abc123"


