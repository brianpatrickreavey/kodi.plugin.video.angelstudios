"""The parental save check can be decided without Kodi or a stream address."""

import base64
import json
import sys
from pathlib import Path

import pytest

_LIB = Path(__file__).resolve().parents[2] / "dev/script.angelstudios.integration-testing/resources/lib"
sys.path.insert(0, str(_LIB))

from angel_read import _operation_name  # noqa: E402
from parental_expect import (  # noqa: E402
    carries,
    filters_from_session,
    leaf_choice,
    session_variables,
    skipped_of,
    update_variables,
)

_TITLE = "6e5bae7e-c0b5-4003-b3d4-871ca410d8f4"


def _token(payload):
    body = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
    return "header." + body + ".sig"


def _preferences():
    return [
        {
            "id": "1",
            "parentId": None,
            "skipped": False,
            "occurrenceTotalCount": 3,
            "displayTitle": "Language",
        },
        {
            "id": "125",
            "parentId": "1",
            "skipped": False,
            "occurrenceTotalCount": 2,
            "displayTitle": "Hell",
        },
        {
            "id": "9",
            "parentId": None,
            "skipped": True,
            "occurrenceTotalCount": 0,
            "displayTitle": "Unused",
        },
    ]


def test_a_mutation_keeps_its_own_name():
    text = "mutation updateSkipCategoryPreferences($language: String!) {"
    assert _operation_name(text) == "updateSkipCategoryPreferences"
    assert _operation_name("query getSkipCategoryPreferences($language: String!) {") == "getSkipCategoryPreferences"


def test_the_flipped_category_is_a_leaf_this_title_uses():
    choice = leaf_choice(_preferences())
    assert choice["id"] == "125"
    assert choice["skipped"] is False
    assert skipped_of(_preferences(), 125) is False


def test_a_saved_skip_is_sent_as_an_integer_for_this_title():
    variables = update_variables("125", True)
    assert variables["contentId"] == _TITLE
    assert variables["updates"] == [{"categoryId": 125, "skipped": True}]
    session = session_variables()["input"]
    assert session["contentId"] == _TITLE
    assert session["streamingArgs"]["maxAudioChannels"] == "CHANNELS_2"
    assert session["streamingArgs"]["drmType"] == "WIDEVINE_L3"
    assert "updates" not in session


def test_the_session_claim_says_whether_the_category_is_skipped():
    url = "https://api.example/streaming/title/master.m3u8?v=8&session=" + _token({"parental_controls": [1, 125]})
    filters = filters_from_session({"createStreamingSession": {"url": url}})
    assert filters == [1, 125]
    assert carries(filters, "125", True) is True
    assert carries(filters, 125, False) is False
    assert carries([1], 125, False) is True


def test_a_session_without_a_filter_list_does_not_repeat_the_address():
    url = "https://cdn.example/secret-session.m3u8?session=not-a-token"
    with pytest.raises(ValueError) as caught:
        filters_from_session({"createStreamingSession": {"url": url}})
    text = str(caught.value)
    assert "secret" not in text
    assert "cdn.example" not in text
    assert "not-a-token" not in text
