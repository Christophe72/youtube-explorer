"""Tests du client SponsorBlock."""

from unittest.mock import Mock

import requests
import pytest

from services.sponsorblock_api import SponsorBlockAPI, SponsorBlockError


def test_segments_success():
    session = Mock(spec=requests.Session)
    session.get.return_value.status_code = 200
    session.get.return_value.json.return_value = [
        {"segment": [10, 20]},
        {"segment": [30.5, 35.5]},
    ]

    api = SponsorBlockAPI(session=session)
    data = api.get_sponsor_segments("abc")

    assert data["segment_count"] == 2
    assert data["total_duration"] == 15.0


def test_segments_404():
    session = Mock(spec=requests.Session)
    session.get.return_value.status_code = 404

    api = SponsorBlockAPI(session=session)
    data = api.get_sponsor_segments("abc")

    assert data["segment_count"] == 0


def test_segments_network_error():
    session = Mock(spec=requests.Session)
    session.get.side_effect = requests.Timeout("boom")

    api = SponsorBlockAPI(session=session)
    with pytest.raises(SponsorBlockError):
        api.get_sponsor_segments("abc")
