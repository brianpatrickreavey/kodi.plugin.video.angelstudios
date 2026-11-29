"""The Discover comparison does not call Angel or Kodi."""

import sys
from pathlib import Path

sys.path.insert(
    0,
    str(
        Path(__file__).resolve().parents[2]
        / "dev/script.angelstudios.integration-testing/resources/lib"
    ),
)

from discover_expect import (  # noqa: E402
    config_difference,
    find_row,
    first_catalog_title,
    list_difference,
    menu_order_problem,
    page_difference,
    row_at,
    unavailable_sentence,
)
from listing import plugin_url, rows  # noqa: E402


def _item(label, action, **params):
    return rows([{"label": label, "file": plugin_url(action=action, **params)}])[0]


def _menu(*pairs):
    return [_item(label, action) for label, action in pairs]


def test_discover_sits_after_dry_bar():
    listed = _menu(
        ("Movies", "movies_menu"),
        ("Dry Bar Comedy Specials", "specials_menu"),
        ("Discover", "discover_menu"),
        ("Settings", "settings"),
    )
    assert menu_order_problem(listed) == ""


def test_menu_order_names_the_row_that_is_in_the_way():
    listed = _menu(
        ("Dry Bar Comedy Specials", "specials_menu"),
        ("Continue Watching", "continue_watching_menu"),
    )
    assert (
        menu_order_problem(listed) == "The row after Dry Bar Comedy Specials is Continue Watching."
    )
    assert menu_order_problem(_menu(("Movies", "movies_menu"))) == (
        "Dry Bar Comedy Specials was not on the main menu."
    )


def test_config_rows_match_names_and_links():
    expected = [
        {"kind": "rail", "title": "New Releases", "id": "rail-1", "rail_type": "STANDARD"},
        {
            "kind": "featured",
            "title": "Seniors",
            "target": {
                "label": "Seniors",
                "action": "seasons_menu",
                "content_type": "movies",
                "project_slug": "seniors",
            },
        },
        {"kind": "unavailable", "title": "Coming Soon to Angel"},
    ]
    listed = [
        _item("New Releases", "discover_rail", rail_id="rail-1", start="1"),
        _item("Seniors", "seasons_menu", content_type="movies", project_slug="seniors"),
        _item("Coming Soon to Angel", "discover_unavailable"),
    ]
    assert config_difference(listed, expected) == ""
    assert (
        config_difference(listed[:2], expected) == "Kodi listed 2 Discover rows. Angel returned 3."
    )


def test_config_difference_names_a_wrong_link():
    expected = [{"kind": "banners", "title": "Hero Banners", "id": "banners-1"}]
    listed = [_item("Hero Banners", "discover_banners", rail_id="other")]
    assert config_difference(listed, expected) == "Row 1 opens a different list."


def test_page_matches_and_requires_load_more():
    page = {
        "items": [
            {
                "label": "Seniors",
                "action": "seasons_menu",
                "content_type": "movies",
                "project_slug": "seniors",
            }
        ],
        "has_next": True,
        "end_cursor": "cursor",
        "next_start": 11,
    }
    listed = [
        _item("Seniors", "seasons_menu", content_type="movies", project_slug="seniors"),
        _item("[Load More...]", "discover_rail", rail_id="rail-1", after="cursor", start="11"),
    ]
    assert page_difference(listed, page, "discover_rail", "rail-1", True) == ""
    assert page_difference(listed[:1], page, "discover_rail", "rail-1", True) == (
        "Angel has another page. Kodi did not show Load More."
    )


def test_banner_load_more_does_not_keep_a_count():
    page = {"items": [], "has_next": True, "end_cursor": "cursor", "next_start": 11}
    listed = [
        _item("[Load More...]", "discover_banners", rail_id="banners-1", after="cursor", start="11")
    ]
    assert page_difference(listed, page, "discover_banners", "banners-1", False) == (
        "Load More on this row keeps a count."
    )


def test_top10_load_more_must_keep_the_count():
    page = {"items": [], "has_next": True, "end_cursor": "cursor", "next_start": 11}
    listed = [_item("[Load More...]", "discover_rail", rail_id="rail-1", after="cursor")]
    assert page_difference(listed, page, "discover_rail", "rail-1", True) == (
        "Load More does not keep the Top 10 count."
    )


def test_list_difference_matches_the_main_menu_list():
    left = [_item("Seniors", "play_episode", episode_guid="guid-1")]
    right = [_item("Seniors", "play_episode", episode_guid="guid-1")]
    assert list_difference(left, right) == ""
    changed = [_item("Seniors", "play_episode", episode_guid="guid-2")]
    assert list_difference(left, changed) == "Title 1 does not match the main menu list."


def test_first_catalog_title_leaves_an_episode_closed():
    episode = _item("Episode", "play_episode", episode_guid="guid-1")
    movie = _item("Seniors", "seasons_menu", content_type="movies", project_slug="seniors")
    assert first_catalog_title([episode, movie])["label"] == "Seniors"
    assert first_catalog_title([episode]) is None


def test_find_row_skips_a_missing_kind():
    expected = [
        {"kind": "rail", "title": "Top 10 Movies", "rail_type": "TOP_10"},
        {"kind": "rail", "title": "New Releases", "rail_type": "STANDARD"},
    ]
    index, item = find_row(expected, "rail", top10=False)
    assert index == 1
    assert item["title"] == "New Releases"
    assert find_row(expected, "banners") == (None, None)
    assert row_at([_item("New Releases", "discover_rail")], 0, "Other") is None


def test_unavailable_sentence_names_the_rows():
    assert (
        unavailable_sentence([])
        == "Angel did not include Coming Soon, In Theaters, or Cast Your Vote."
    )
    assert unavailable_sentence(["In Theaters"]) == (
        "In Theaters points at the not-available list. It was not opened."
    )
