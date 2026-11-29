"""Discover rows, the stored list id, and the Angel calls behind them."""

import base64
import json
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import xbmcplugin
from unittest.mock import MagicMock

from resources.lib.angel_interface import AngelStudiosInterface
import discover

ADDON_ROOT = Path(__file__).resolve().parents[2] / "plugin.video.angelstudios"
GRAPHQL_DIR = ADDON_ROOT / "resources" / "lib" / "angel_graphql"
STRINGS_PO = ADDON_ROOT / "resources" / "language" / "resource.language.en_gb" / "strings.po"
SETTINGS_XML = ADDON_ROOT / "resources" / "settings.xml"

FAILED = "Failed to load Discover."
EMPTY = "Nothing to show right now."
UNAVAILABLE = "This list is not available yet."
LOAD_MORE = "[Load More...]"


def _movie(name="Seniors", slug="seniors", typename="ContentMovie"):
    project_type = {"ContentMovie": "movie", "ContentSeries": "series", "ContentSpecial": "special"}
    return {
        "__typename": typename,
        "id": f"id-{slug}",
        "name": name,
        "projectSlug": f"display-{slug}",
        "project": {"slug": slug, "name": name, "projectType": project_type[typename]},
    }


def _edge(node):
    return {"node": node}


def _connection(nodes, has_next=False, cursor=None, content_key="content"):
    edges = []
    for node in nodes:
        if content_key:
            edges.append({"node": {content_key: node}})
        else:
            edges.append(_edge(node))
    return {
        "edges": edges,
        "pageInfo": {"hasNextPage": has_next, "endCursor": cursor},
    }


def _config(nodes, has_next=False, cursor=None):
    return {
        "id": "config",
        "itemsConnection": {
            "edges": [_edge(node) for node in nodes],
            "pageInfo": {"hasNextPage": has_next, "endCursor": cursor},
        },
    }


def _jwt(payload):
    body = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
    return f"header.{body}.signature"


def _api(signed_in=False, token=None):
    auth = MagicMock()
    auth.validate_session.return_value = signed_in
    auth.session_store.get_token.return_value = token
    api = AngelStudiosInterface(auth, logger=MagicMock(), query_path=str(GRAPHQL_DIR))
    api.session.headers = {"Authorization": "Bearer stale", "x-viewer-profile-id": "stale"}
    return api


def _ok(data):
    return {"data": data, "errors": [], "network": False}


def _stub(api, responder):
    calls = []

    def fake(operation, variables=None, require_auth=True, raw_query=None):
        calls.append(
            {
                "operation": operation,
                "variables": variables,
                "require_auth": require_auth,
                "headers": dict(api.session.headers),
            }
        )
        return responder(operation, variables)

    api._graphql_result = fake
    return calls


def _directory(mock_add_item, mock_list_item):
    rows = []
    for index, call in enumerate(mock_add_item.call_args_list):
        params = dict(parse_qsl(urlsplit(call[0][1]).query))
        label = mock_list_item.call_args_list[index].kwargs["label"]
        rows.append({"label": label, "folder": call[0][3], **params})
    return rows


def _stored(ui, values):
    saved = dict(values)

    def get_string(key):
        if key in saved:
            return saved[key]
        return ""

    def set_string(key, value):
        saved[key] = value

    ui.addon.getSettingString.side_effect = get_string
    ui.addon.setSettingString.side_effect = set_string
    return saved


class TestDiscoverParsing:
    def test_unknown_rows_are_omitted_and_neighbors_stay(self):
        page = discover.parse_config_page(
            _config(
                [
                    {
                        "__typename": "DiscoverRail",
                        "id": "rail-1",
                        "type": "STANDARD",
                        "title": "New Releases",
                    },
                    {"__typename": "PlaylistRail", "id": "playlist", "title": "My List"},
                    {"__typename": "JSONAnyRail", "id": "json", "title": "Anything"},
                    "not-a-node",
                    {
                        "__typename": "DiscoverRail",
                        "id": "",
                        "type": "STANDARD",
                        "title": "Missing id",
                    },
                    {
                        "__typename": "DiscoverRail",
                        "id": "rail-2",
                        "type": "STANDARD",
                        "title": "   ",
                    },
                    {
                        "__typename": "ContinueWatchingRail",
                        "id": "cw",
                        "title": "Continue Watching",
                    },
                ]
            )
        )

        assert page is not None
        assert [row["title"] for row in page["rows"]] == ["New Releases", "Continue Watching"]
        assert page["rows"][0]["kind"] == "rail"
        assert page["rows"][0]["rail_type"] == "STANDARD"
        assert page["rows"][1]["kind"] == "continue"
        assert page["has_next"] is False

    def test_featured_episode_season_and_blank_title(self):
        page = discover.parse_config_page(
            _config(
                [
                    {"__typename": "DiscoverFeaturedTitle", "id": "feature-1", "content": _movie()},
                    {
                        "__typename": "DiscoverFeaturedTitle",
                        "id": "feature-blank",
                        "content": _movie(name="  "),
                    },
                    {
                        "__typename": "DiscoverFeaturedTitle",
                        "id": "feature-episode",
                        "content": {
                            "__typename": "ContentEpisode",
                            "id": "episode-1",
                            "name": "Pilot",
                            "project": {"slug": "homestead-series", "projectType": "series"},
                        },
                    },
                    {
                        "__typename": "DiscoverFeaturedTitle",
                        "id": "feature-season",
                        "content": {
                            "__typename": "ContentSeason",
                            "id": "season-1",
                            "name": "",
                            "seasonNumber": 2,
                            "project": {
                                "slug": "homestead-series",
                                "name": "Homestead: The Series",
                                "projectType": "series",
                            },
                        },
                    },
                    {
                        "__typename": "ComingSoonRail",
                        "id": "soon",
                        "title": "Coming Soon to Angel",
                    },
                    {"__typename": "TheatricalRail", "id": "theaters", "title": "In Theaters"},
                    {"__typename": "GuildTorchVotingRail", "id": "vote", "title": "Cast Your Vote"},
                    {
                        "__typename": "UserDefaultWatchListRail",
                        "id": "saved",
                        "title": "From Your Watchlist",
                    },
                    {
                        "__typename": "RecommendationTitleRail",
                        "id": "picks",
                        "title": "Top Picks For You",
                    },
                    {
                        "__typename": "RecommendationBannerRail",
                        "id": "hero",
                        "title": "Hero Banners",
                    },
                ]
            )
        )

        assert page is not None
        kinds = [row["kind"] for row in page["rows"]]
        assert kinds == [
            "featured",
            "featured",
            "featured",
            "unavailable",
            "unavailable",
            "unavailable",
            "watchlist",
            "recommendations",
            "banners",
        ]
        movie = page["rows"][0]["target"]
        assert movie["label"] == "Seniors"
        assert movie["action"] == "seasons_menu"
        assert movie["content_type"] == "movies"
        assert movie["project_slug"] == "seniors"
        assert movie["is_folder"] is True
        episode = page["rows"][1]["target"]
        assert episode["action"] == "play_episode"
        assert episode["episode_guid"] == "episode-1"
        assert episode["project_slug"] == "homestead-series"
        assert episode["content_type"] == "series"
        assert episode["is_folder"] is False
        season = page["rows"][2]["target"]
        assert season["label"] == "Season 2"
        assert season["action"] == "episodes_menu"
        assert season["season_id"] == "season-1"
        assert season["content_type"] == "series"
        assert season["is_folder"] is True

    def test_a_season_without_a_catalog_type_is_omitted(self):
        page = discover.parse_config_page(
            _config(
                [
                    {
                        "__typename": "DiscoverFeaturedTitle",
                        "content": {
                            "__typename": "ContentSeason",
                            "id": "season-1",
                            "seasonNumber": True,
                            "project": {"slug": "homestead-series"},
                        },
                    }
                ]
            )
        )

        assert page is not None
        assert page["rows"] == []

    def test_top_10_numbers_edges_including_skipped_titles(self):
        rail = {
            "id": "top",
            "type": "TOP_10",
            "itemsConnection": _connection(
                [
                    {"__typename": "ContentMovie", "name": " ", "project": {"slug": "blank"}},
                    _movie("Homestead: The Series", "homestead-series", "ContentSeries"),
                    _movie("Dry Bar", "dry-bar", "ContentSpecial"),
                ],
                has_next=True,
                cursor="page-2",
            ),
        }

        page = discover.parse_rail_page(rail, 11)

        assert page is not None
        assert [item["label"] for item in page["items"]] == [
            "12 Homestead: The Series",
            "13 Dry Bar",
        ]
        assert page["items"][0]["content_type"] == "series"
        assert page["items"][1]["content_type"] == "specials"
        assert page["has_next"] is True
        assert page["end_cursor"] == "page-2"
        assert page["next_start"] == 14

    def test_next_page_requires_a_cursor(self):
        rail = {
            "type": "STANDARD",
            "itemsConnection": _connection([_movie()], has_next=True, cursor=""),
        }

        page = discover.parse_rail_page(rail, 0)

        assert page is not None
        assert page["items"][0]["label"] == "Seniors"
        assert page["has_next"] is False
        assert page["next_start"] == 2

    def test_recommendation_page_can_be_empty(self):
        page = discover.parse_recommendation_page(
            {"itemsConnection": _connection([], content_key="title")},
            True,
        )

        assert page == {"items": [], "has_next": False, "end_cursor": None, "next_start": 1}

    def test_banners_use_the_project_or_the_title_type(self):
        page = discover.parse_banner_page(
            {
                "itemsConnection": {
                    "edges": [
                        {
                            "node": {
                                "banner": {
                                    "project": {
                                        "slug": "david",
                                        "name": "DAVID",
                                        "projectType": "movie",
                                    }
                                }
                            }
                        },
                        {
                            "node": {
                                "banner": {
                                    "project": {
                                        "slug": "young-david",
                                        "name": "Young DAVID",
                                        "title": {"__typename": "ContentSeries"},
                                    }
                                }
                            }
                        },
                        {
                            "node": {
                                "banner": {
                                    "project": {
                                        "slug": "",
                                        "name": "No Slug",
                                        "projectType": "movie",
                                    }
                                }
                            }
                        },
                        {
                            "node": {
                                "banner": {
                                    "project": {
                                        "slug": "no-name",
                                        "name": " ",
                                        "projectType": "series",
                                    }
                                }
                            }
                        },
                        {
                            "node": {
                                "banner": {
                                    "project": {
                                        "slug": "other",
                                        "name": "Other",
                                        "projectType": "podcast",
                                    }
                                }
                            }
                        },
                        "not-an-edge",
                    ],
                    "pageInfo": {"hasNextPage": True, "endCursor": "more-banners"},
                }
            }
        )

        assert page is not None
        assert [
            (item["label"], item["content_type"], item["project_slug"]) for item in page["items"]
        ] == [
            ("DAVID", "movies", "david"),
            ("Young DAVID", "series", "young-david"),
        ]
        assert page["has_next"] is True
        assert page["end_cursor"] == "more-banners"

    def test_unusable_payloads_fail_the_page(self):
        assert discover.parse_config_page(None) is None
        assert discover.parse_config_page({"itemsConnection": {}}) is None
        assert discover.parse_rail_page({"title": "New Releases"}) is None
        assert discover.parse_recommendation_page(None) is None
        assert discover.parse_banner_page({"itemsConnection": None}) is None
        assert discover.title_target({"__typename": "ContentEpisode", "name": "Pilot"}) is None

    def test_odd_shapes_are_omitted(self):
        page = discover.parse_config_page(
            {
                "itemsConnection": {
                    "edges": [
                        {"node": {"title": "No type"}},
                        {"node": {"__typename": "DiscoverFeaturedTitle", "content": None}},
                        {
                            "node": {
                                "__typename": "DiscoverFeaturedTitle",
                                "content": {"name": "No type"},
                            }
                        },
                        {
                            "node": {
                                "__typename": "DiscoverFeaturedTitle",
                                "content": {"__typename": "Other"},
                            }
                        },
                        {
                            "node": {
                                "__typename": "DiscoverFeaturedTitle",
                                "content": {
                                    "__typename": "ContentSeason",
                                    "id": "season-1",
                                    "project": {
                                        "slug": "show",
                                        "name": "Show",
                                        "projectType": "series",
                                    },
                                },
                            }
                        },
                        {
                            "node": {
                                "__typename": "DiscoverFeaturedTitle",
                                "content": {
                                    "__typename": "ContentSeason",
                                    "id": "season-2",
                                    "project": {"slug": "show", "projectType": "series"},
                                },
                            }
                        },
                        "edge",
                    ],
                    "pageInfo": "nope",
                }
            }
        )

        assert page is not None
        assert [row["title"] for row in page["rows"]] == ["Show"]
        assert page["has_next"] is False
        assert discover.parse_config_page({"itemsConnection": None}) is None
        assert discover.parse_config_page({"itemsConnection": {"edges": None}}) is None
        assert discover.parse_rail_page(None) is None
        rail = discover.parse_rail_page(
            {"type": "STANDARD", "itemsConnection": {"edges": ["edge"], "pageInfo": {}}}
        )
        assert rail is not None
        assert rail["items"] == []
        recommendations = discover.parse_recommendation_page(
            {"itemsConnection": {"edges": ["edge"]}}
        )
        assert recommendations is not None
        assert recommendations["items"] == []
        assert discover.parse_banner_page(None) is None
        assert discover.parse_banner_page({"itemsConnection": {"edges": None}}) is None
        assert discover.title_target(None) is None
        assert discover.title_target({"name": "No type"}) is None


class TestDiscoverQueries:
    def test_documents_use_the_operation_names(self):
        api = _api()
        names = (
            "generateDiscoverConfig",
            "isDiscoverConfigExpired",
            "getDiscoverConfig",
            "discoverRail",
            "recommendationTitleRail",
            "recommendationBannerRail",
        )
        for name in names:
            assert name in api._load_query(name)

        fragment = api._load_fragment("DiscoverTitle")
        assert "fragment DiscoverTitle on DiscoverContent" in fragment
        assert "recommendationTitleRail(input: { railId: $railId })" in api._load_query(
            "recommendationTitleRail"
        )
        assert "recommendationBannerRail(input: { railId: $railId })" in api._load_query(
            "recommendationBannerRail"
        )
        assert "discoverRail(railId: $railId)" in api._load_query("discoverRail")
        banner = api._load_query("recommendationBannerRail")
        title_block = banner.split("title {", 1)[1].split("}", 1)[0]
        assert "__typename" in title_block
        assert "id" not in title_block


class TestDiscoverInterface:
    def test_reuses_a_stored_id_for_the_same_viewer(self):
        api = _api(signed_in=False)
        calls = _stub(
            api,
            lambda operation, variables: _ok(
                {
                    "isDiscoverConfigExpired": {"expired": False},
                    "getDiscoverConfig": _config(
                        [
                            {
                                "__typename": "ContinueWatchingRail",
                                "id": "cw",
                                "title": "Continue Watching",
                            }
                        ]
                    ),
                }
            ),
        )

        result = api.load_discover_config("stored-id", "signed-out")

        assert result is not None
        assert result["id"] == "stored-id"
        assert result["viewer"] == "signed-out"
        assert result["rows"][0]["title"] == "Continue Watching"
        assert [call["operation"] for call in calls] == [
            "isDiscoverConfigExpired",
            "getDiscoverConfig",
        ]
        assert calls[0]["require_auth"] is False
        assert calls[1]["variables"]["first"] == 20
        assert calls[1]["variables"]["after"] is None
        assert "Authorization" not in calls[0]["headers"]
        api.auth_core.ensure_valid_session.assert_not_called()

    def test_a_different_viewer_gets_a_new_id(self):
        api = _api(signed_in=False)
        calls = _stub(
            api,
            lambda operation, variables: _ok(
                {
                    "generateDiscoverConfig": {"id": "fresh-id"},
                    "getDiscoverConfig": _config([]),
                }
            ),
        )

        result = api.load_discover_config("stored-id", "account-1")

        assert result == {"id": "fresh-id", "viewer": "signed-out", "rows": []}
        assert [call["operation"] for call in calls] == [
            "generateDiscoverConfig",
            "getDiscoverConfig",
        ]

    def test_an_expired_id_is_replaced(self):
        api = _api(signed_in=False)
        calls = _stub(
            api,
            lambda operation, variables: _ok(
                {
                    "isDiscoverConfigExpired": {"expired": True},
                    "generateDiscoverConfig": {"id": "fresh-id"},
                    "getDiscoverConfig": _config([]),
                }
            ),
        )

        result = api.load_discover_config("stored-id", "signed-out")

        assert result is not None
        assert result["id"] == "fresh-id"
        assert [call["operation"] for call in calls][0] == "isDiscoverConfigExpired"
        assert "generateDiscoverConfig" in [call["operation"] for call in calls]

    def test_expiry_failure_does_not_generate(self):
        api = _api(signed_in=False)
        calls = _stub(
            api, lambda operation, variables: {"data": None, "errors": [], "network": True}
        )

        assert api.load_discover_config("stored-id", "signed-out") is None
        assert [call["operation"] for call in calls] == ["isDiscoverConfigExpired"]

    def test_a_bad_expiry_payload_does_not_generate(self):
        api = _api(signed_in=False)
        calls = _stub(
            api, lambda operation, variables: _ok({"isDiscoverConfigExpired": {"expired": "no"}})
        )

        assert api.load_discover_config("stored-id", "signed-out") is None
        assert calls[0]["operation"] == "isDiscoverConfigExpired"
        assert len(calls) == 1

    def test_generate_failure_does_not_read_the_config(self):
        api = _api(signed_in=False)
        calls = _stub(
            api, lambda operation, variables: _ok({"generateDiscoverConfig": {"id": "  "}})
        )

        assert api.load_discover_config(None, None) is None
        assert [call["operation"] for call in calls] == ["generateDiscoverConfig"]

    def test_a_later_page_failure_fails_the_load(self):
        api = _api(signed_in=False)
        pages = {"count": 0}

        def respond(operation, variables):
            if operation == "generateDiscoverConfig":
                return _ok({"generateDiscoverConfig": {"id": "fresh-id"}})
            pages["count"] += 1
            if pages["count"] == 1:
                return _ok(
                    {
                        "getDiscoverConfig": _config(
                            [
                                {
                                    "__typename": "ContinueWatchingRail",
                                    "id": "cw",
                                    "title": "Continue Watching",
                                }
                            ],
                            has_next=True,
                            cursor="page-2",
                        )
                    }
                )
            return {
                "data": {"getDiscoverConfig": {}},
                "errors": [{"message": "nope"}],
                "network": False,
            }

        calls = _stub(api, respond)

        assert api.load_discover_config("", "") is None
        assert [call["operation"] for call in calls].count("getDiscoverConfig") == 2

    def test_eleven_pages_returns_every_row(self):
        api = _api(signed_in=False)

        def respond(operation, variables):
            if operation == "generateDiscoverConfig":
                return _ok({"generateDiscoverConfig": {"id": "fresh-id"}})
            page = 0 if variables.get("after") is None else int(variables["after"])
            has_next = page < 10
            return _ok(
                {
                    "getDiscoverConfig": _config(
                        [
                            {
                                "__typename": "ContinueWatchingRail",
                                "id": f"cw-{page}",
                                "title": f"Row {page}",
                            }
                        ],
                        has_next=has_next,
                        cursor=None if not has_next else str(page + 1),
                    )
                }
            )

        calls = _stub(api, respond)

        result = api.load_discover_config("", "")

        assert result is not None
        assert [row["title"] for row in result["rows"]] == [f"Row {page}" for page in range(11)]
        assert [call["operation"] for call in calls].count("getDiscoverConfig") == 11

    def test_repeated_cursor_fails_the_load(self):
        api = _api(signed_in=False)

        def respond(operation, variables):
            if operation == "generateDiscoverConfig":
                return _ok({"generateDiscoverConfig": {"id": "fresh-id"}})
            return _ok(
                {
                    "getDiscoverConfig": _config(
                        [
                            {
                                "__typename": "ContinueWatchingRail",
                                "id": "cw",
                                "title": "Continue Watching",
                            }
                        ],
                        has_next=True,
                        cursor="next",
                    )
                }
            )

        calls = _stub(api, respond)

        assert api.load_discover_config("", "") is None
        assert [call["operation"] for call in calls].count("getDiscoverConfig") == 2
        api.log.error.assert_any_call("Discover config page did not advance")

    def test_signed_in_uses_the_viewer_sub(self):
        token = _jwt({"sub": "account-1"})
        api = _api(signed_in=True, token=token)
        calls = _stub(
            api,
            lambda operation, variables: _ok(
                {
                    "isDiscoverConfigExpired": {"expired": False},
                    "getDiscoverConfig": _config([]),
                }
            ),
        )

        result = api.load_discover_config("stored-id", "account-1")

        assert result is not None
        assert result["viewer"] == "account-1"
        assert calls[0]["headers"]["Authorization"] == f"Bearer {token}"
        assert calls[0]["headers"]["x-viewer-profile-id"] == "account-1"
        assert calls[0]["require_auth"] is False
        api.auth_core.ensure_valid_session.assert_called_once_with()

    def test_a_token_without_sub_stays_distinct_from_signed_out(self):
        api = _api(signed_in=True, token=_jwt({"email": "viewer@example.com"}))
        _stub(
            api,
            lambda operation, variables: _ok(
                {"generateDiscoverConfig": {"id": "fresh"}, "getDiscoverConfig": _config([])}
            ),
        )

        result = api.load_discover_config("stored-id", "signed-out")

        assert result is not None
        assert result["viewer"] == "signed-in"
        assert "x-viewer-profile-id" not in api.session.headers

    def test_session_failures_do_not_guess_signed_out(self):
        api = _api(signed_in=True, token=_jwt({"sub": "account-1"}))
        api.auth_core.ensure_valid_session.side_effect = RuntimeError("refresh failed")
        calls = _stub(api, lambda operation, variables: _ok({}))

        assert api.load_discover_config("stored-id", "account-1") is None
        assert calls == []

        api.auth_core.validate_session.side_effect = RuntimeError("check failed")
        assert api.load_discover_config("stored-id", "account-1") is None
        assert calls == []

    def test_a_signed_in_session_without_a_token_fails(self):
        api = _api(signed_in=True, token=None)
        calls = _stub(api, lambda operation, variables: _ok({}))

        assert api.load_discover_config("", "") is None
        assert calls == []

    def test_null_config_is_not_read_again(self):
        api = _api(signed_in=False)
        calls = _stub(
            api,
            lambda operation, variables: _ok(
                {"generateDiscoverConfig": {"id": "fresh"}, "getDiscoverConfig": None}
            ),
        )

        assert api.load_discover_config("", "") is None
        assert [call["operation"] for call in calls].count("getDiscoverConfig") == 1

    def test_rail_recommendation_and_banner_pages(self):
        api = _api(signed_in=False)

        def respond(operation, variables):
            if operation == "discoverRail":
                return _ok(
                    {
                        "discoverRail": {
                            "type": "TOP_10",
                            "itemsConnection": _connection(
                                [_movie()], has_next=True, cursor="more"
                            ),
                        }
                    }
                )
            if operation == "recommendationTitleRail":
                return _ok(
                    {
                        "recommendationTitleRail": {
                            "itemsConnection": _connection([], content_key="title")
                        }
                    }
                )
            if operation == "recommendationBannerRail":
                return _ok(
                    {
                        "recommendationBannerRail": {
                            "itemsConnection": {
                                "edges": [
                                    {
                                        "node": {
                                            "banner": {
                                                "project": {
                                                    "slug": "david",
                                                    "name": "DAVID",
                                                    "projectType": "movie",
                                                }
                                            }
                                        }
                                    }
                                ],
                                "pageInfo": {"hasNextPage": False, "endCursor": None},
                            }
                        }
                    }
                )
            return {"data": None, "errors": [], "network": True}

        calls = _stub(api, respond)

        rail = api.load_discover_rail("rail&id", after="", start=11)
        assert rail is not None
        assert rail["items"][0]["label"] == "11 Seniors"
        assert rail["next_start"] == 12
        assert calls[-1]["variables"] == {"railId": "rail&id", "first": 10, "after": None}
        assert calls[-1]["require_auth"] is False

        empty = api.load_discover_recommendations("picks", after="cursor", start=0)
        assert empty == {"items": [], "has_next": False, "end_cursor": None, "next_start": 1}
        assert calls[-1]["variables"]["after"] == "cursor"
        assert calls[-1]["variables"]["first"] == 10

        banners = api.load_discover_banners("hero", after=None)
        assert banners is not None
        assert banners["items"][0]["project_slug"] == "david"

        assert api.load_discover_rail("") is None
        assert api.load_discover_rail("rail", start=True)["items"][0]["label"] == "1 Seniors"

    def test_a_network_result_that_is_not_a_dict_fails(self):
        api = _api(signed_in=False)
        _stub(api, lambda operation, variables: "offline")

        assert api.load_discover_banners("hero") is None


class TestDiscoverMenu:
    def test_fresh_menu_hides_discover_until_the_setting_is_on(self, ui_interface, mock_xbmc):
        ui, _logger, angel = ui_interface

        ui.main_menu()
        labels = [item["label"] for item in ui.menu_handler.menu_items]
        assert labels == ["Movies", "Series", "Dry Bar Comedy Specials", "Settings"]

        ui.addon.getSettingBool.side_effect = lambda key: True
        ui.main_menu()
        labels = [item["label"] for item in ui.menu_handler.menu_items]
        assert labels == [
            "Movies",
            "Series",
            "Dry Bar Comedy Specials",
            "Discover",
            "Continue Watching",
            "Watchlist",
            "Podcasts",
            "Livestreams",
            "Settings",
        ]

        angel.auth_core.validate_session.return_value = True
        ui.main_menu()
        labels = [item["label"] for item in ui.menu_handler.menu_items]
        assert labels[-2:] == ["Guild Voting", "Settings"]
        assert "Discover" in labels

    def test_rows_open_the_matching_screens(self, ui_interface, mock_xbmc):
        ui, _logger, angel = ui_interface
        _stored(ui, {"discover_config_id": "stored-id", "discover_config_viewer": "signed-out"})
        parsed = discover.parse_config_page(
            _config(
                [
                    {
                        "__typename": "DiscoverRail",
                        "id": "rail&1",
                        "type": "TOP_10",
                        "title": "Top 10 Movies",
                    },
                    {"__typename": "DiscoverFeaturedTitle", "id": "feature", "content": _movie()},
                    {
                        "__typename": "RecommendationBannerRail",
                        "id": "hero",
                        "title": "Hero Banners",
                    },
                    {
                        "__typename": "ContinueWatchingRail",
                        "id": "cw",
                        "title": "Continue Watching",
                    },
                    {
                        "__typename": "UserDefaultWatchListRail",
                        "id": "saved",
                        "title": "From Your Watchlist",
                    },
                    {
                        "__typename": "RecommendationTitleRail",
                        "id": "picks",
                        "title": "Top Picks For You",
                    },
                    {"__typename": "ComingSoonRail", "id": "soon", "title": "Coming Soon to Angel"},
                    {"__typename": "TheatricalRail", "id": "theaters", "title": "In Theaters"},
                    {"__typename": "GuildTorchVotingRail", "id": "vote", "title": "Cast Your Vote"},
                ]
            )
        )
        assert parsed is not None
        parsed["rows"].extend(
            [
                {"kind": "continue", "title": ""},
                {"kind": "continue", "title": 5},
                {"kind": "featured", "title": "Missing", "target": None},
                {"kind": "rail", "title": "No id", "id": ""},
            ]
        )
        angel.load_discover_config.return_value = {
            "id": "stored-id",
            "viewer": "signed-out",
            "rows": parsed["rows"],
        }
        ui.addon.getSettingBool.side_effect = lambda key: False

        ui.discover_menu()

        angel.load_discover_config.assert_called_once_with("stored-id", "signed-out")
        rows = _directory(mock_xbmc[0], mock_xbmc[2])
        assert [(row["label"], row["action"], row["folder"]) for row in rows] == [
            ("Top 10 Movies", "discover_rail", True),
            ("Seniors", "seasons_menu", True),
            ("Hero Banners", "discover_banners", True),
            ("Continue Watching", "continue_watching_menu", True),
            ("From Your Watchlist", "watchlist_menu", True),
            ("Top Picks For You", "discover_recommendations", True),
            ("Coming Soon to Angel", "discover_unavailable", False),
            ("In Theaters", "discover_unavailable", False),
            ("Cast Your Vote", "discover_unavailable", False),
        ]
        assert rows[0]["rail_id"] == "rail&1"
        assert rows[0]["start"] == "1"
        assert rows[1]["content_type"] == "movies"
        assert rows[1]["project_slug"] == "seniors"
        assert rows[5]["rail_id"] == "picks"
        mock_xbmc[1].assert_called_once_with(ui.handle)
        xbmcplugin.setContent.assert_called_with(ui.handle, "videos")

    def test_empty_config_ends_the_directory(self, ui_interface, mock_xbmc):
        ui, _logger, angel = ui_interface
        saved = _stored(ui, {})
        angel.load_discover_config.return_value = {
            "id": "fresh-id",
            "viewer": "signed-out",
            "rows": [],
        }

        show_error, show_notification = _patch_messages(ui)
        assert ui.discover_menu() is True

        show_notification.assert_called_once_with(EMPTY)
        show_error.assert_not_called()
        mock_xbmc[1].assert_called_once_with(ui.handle)
        assert saved["discover_config_id"] == "fresh-id"
        assert saved["discover_config_viewer"] == "signed-out"

    def test_load_failure_keeps_the_stored_id(self, ui_interface, mock_xbmc):
        ui, _logger, angel = ui_interface
        saved = _stored(
            ui, {"discover_config_id": "stored-id", "discover_config_viewer": "signed-out"}
        )
        angel.load_discover_config.return_value = None

        show_error, show_notification = _patch_messages(ui)
        assert ui.discover_menu() is False

        show_error.assert_called_once_with(FAILED)
        show_notification.assert_not_called()
        mock_xbmc[1].assert_not_called()
        assert saved["discover_config_id"] == "stored-id"

    def test_a_save_failure_still_shows_the_rows(self, ui_interface, mock_xbmc):
        ui, _logger, angel = ui_interface
        ui.addon.getSettingString.side_effect = lambda key: ""
        ui.addon.setSettingString.side_effect = RuntimeError("disk")
        angel.load_discover_config.return_value = {
            "id": "fresh-id",
            "viewer": "signed-out",
            "rows": [{"kind": "continue", "title": "Continue Watching"}],
        }

        show_error, _show_notification = _patch_messages(ui)
        assert ui.discover_menu() is True

        show_error.assert_not_called()
        rows = _directory(mock_xbmc[0], mock_xbmc[2])
        assert rows[0]["label"] == "Continue Watching"
        assert rows[0]["action"] == "continue_watching_menu"

    def test_missing_id_does_not_overwrite_storage(self, ui_interface, mock_xbmc):
        ui, _logger, angel = ui_interface
        saved = _stored(ui, {"discover_config_id": "stored-id"})
        angel.load_discover_config.return_value = {
            "rows": [{"kind": "watchlist", "title": "From Your Watchlist"}],
            "id": "",
            "viewer": "",
        }

        _patch_messages(ui)
        ui.discover_menu()

        assert saved == {"discover_config_id": "stored-id"}
        assert _directory(mock_xbmc[0], mock_xbmc[2])[0]["action"] == "watchlist_menu"

    def test_unreadable_settings_still_request_a_list(self, ui_interface, mock_xbmc):
        ui, logger, angel = ui_interface
        ui.addon.getSettingString.side_effect = RuntimeError("settings")
        angel.load_discover_config.return_value = None
        show_error, _show_notification = _patch_messages(ui)

        ui.discover_menu()

        angel.load_discover_config.assert_called_once_with("", "")
        show_error.assert_called_once_with(FAILED)
        logger.warning.assert_called()

    def test_a_non_string_setting_is_not_a_stored_id(self, ui_interface, mock_xbmc):
        ui, _logger, angel = ui_interface
        ui.addon.getSettingString.side_effect = None
        ui.addon.getSettingString.return_value = None
        angel.load_discover_config.return_value = None
        _patch_messages(ui)

        ui.discover_menu()

        angel.load_discover_config.assert_called_once_with("", "")

    def test_loader_exception_is_a_failed_load(self, ui_interface, mock_xbmc):
        ui, _logger, angel = ui_interface
        _stored(ui, {})
        angel.load_discover_config.side_effect = RuntimeError("boom")
        show_error, _show_notification = _patch_messages(ui)

        assert ui.discover_menu() is False
        show_error.assert_called_once_with(FAILED)
        mock_xbmc[1].assert_not_called()

    def test_unavailable_does_not_open_a_catalog(self, ui_interface, mock_xbmc):
        ui, _logger, _angel = ui_interface
        xbmcplugin.setResolvedUrl.reset_mock()
        show_error, _show_notification = _patch_messages(ui)

        assert ui.discover_unavailable() is False

        show_error.assert_called_once_with(UNAVAILABLE)
        mock_xbmc[1].assert_not_called()
        xbmcplugin.setResolvedUrl.assert_called_once()
        assert xbmcplugin.setResolvedUrl.call_args[0][1] is False

    def test_rail_load_more_keeps_the_cursor_and_the_next_index(self, ui_interface, mock_xbmc):
        ui, _logger, angel = ui_interface
        angel.load_discover_rail.return_value = {
            "items": [
                {
                    "label": "11 Homestead: The Series",
                    "action": "seasons_menu",
                    "content_type": "series",
                    "project_slug": "homestead-series",
                    "is_folder": True,
                },
                {
                    "label": "Pilot",
                    "action": "play_episode",
                    "project_slug": "homestead-series",
                    "episode_guid": "episode-1",
                    "content_type": "series",
                    "is_folder": False,
                },
            ],
            "has_next": True,
            "end_cursor": "cursor",
            "next_start": 21,
        }

        assert ui.discover_rail("rail&1", after="", start="11") is True

        angel.load_discover_rail.assert_called_once_with("rail&1", after=None, start=11)
        rows = _directory(mock_xbmc[0], mock_xbmc[2])
        assert rows[0]["label"] == "11 Homestead: The Series"
        assert rows[0]["folder"] is True
        assert rows[1]["action"] == "play_episode"
        assert rows[1]["episode_guid"] == "episode-1"
        assert rows[1]["folder"] is False
        assert rows[2]["label"] == LOAD_MORE
        assert rows[2]["action"] == "discover_rail"
        assert rows[2]["after"] == "cursor"
        assert rows[2]["start"] == "21"
        assert rows[2]["rail_id"] == "rail&1"
        mock_xbmc[1].assert_called_once_with(ui.handle)

    def test_bad_start_and_a_failed_rail_do_not_draw_a_list(self, ui_interface, mock_xbmc):
        ui, _logger, angel = ui_interface
        angel.load_discover_rail.return_value = {
            "items": [],
            "has_next": False,
            "end_cursor": None,
            "next_start": 1,
        }
        show_error, show_notification = _patch_messages(ui)

        assert ui.discover_rail("rail-1", after=None, start="nope") is True
        angel.load_discover_rail.assert_called_once_with("rail-1", after=None, start=1)
        show_error.assert_not_called()
        show_notification.assert_not_called()
        mock_xbmc[1].assert_called_once_with(ui.handle)

        mock_xbmc[1].reset_mock()
        angel.load_discover_rail.return_value = None
        assert ui.discover_rail("rail-1", start=5) is False
        show_error.assert_called_once_with(FAILED)
        mock_xbmc[1].assert_not_called()

        show_error.reset_mock()
        angel.load_discover_rail.return_value = {
            "items": [],
            "has_next": False,
            "end_cursor": None,
            "next_start": 1,
        }
        assert ui.discover_rail("rail-1", start=True) is True
        angel.load_discover_rail.assert_called_with("rail-1", after=None, start=1)

        show_error.reset_mock()
        assert ui.discover_rail("", start=True) is False
        show_error.assert_called_once_with(FAILED)

    def test_an_empty_recommendation_page_is_not_a_failure(self, ui_interface, mock_xbmc):
        ui, _logger, angel = ui_interface
        angel.load_discover_recommendations.return_value = {
            "items": [],
            "has_next": False,
            "end_cursor": None,
            "next_start": 1,
        }
        show_error, show_notification = _patch_messages(ui)

        assert ui.discover_recommendations("picks", after="cursor", start="0") is True

        angel.load_discover_recommendations.assert_called_once_with(
            "picks", after="cursor", start=1
        )
        show_error.assert_not_called()
        show_notification.assert_not_called()
        mock_xbmc[1].assert_called_once_with(ui.handle)

    def test_banner_load_more_has_no_index(self, ui_interface, mock_xbmc):
        ui, _logger, angel = ui_interface
        angel.load_discover_banners.return_value = {
            "items": [],
            "has_next": True,
            "end_cursor": "more",
            "next_start": 99,
        }

        assert ui.discover_banners("hero") is True

        angel.load_discover_banners.assert_called_once_with("hero", after=None)
        rows = _directory(mock_xbmc[0], mock_xbmc[2])
        assert rows[0]["label"] == LOAD_MORE
        assert rows[0]["action"] == "discover_banners"
        assert rows[0]["after"] == "more"
        assert "start" not in rows[0]

    def test_banner_failure_and_a_missing_loader(self, ui_interface, mock_xbmc):
        ui, _logger, angel = ui_interface
        angel.load_discover_banners.side_effect = RuntimeError("boom")
        show_error, _show_notification = _patch_messages(ui)

        assert ui.discover_banners("hero") is False
        show_error.assert_called_once_with(FAILED)
        mock_xbmc[1].assert_not_called()

        show_error.reset_mock()
        angel.load_discover_banners = None
        assert ui.discover_banners("hero") is False
        show_error.assert_called_once_with(FAILED)

        show_error.reset_mock()
        angel.load_discover_config = None
        assert ui.discover_menu() is False
        show_error.assert_called_once_with(FAILED)

    def test_settings_text_and_hidden_storage(self):
        settings = SETTINGS_XML.read_text(encoding="utf-8")
        discover_setting = settings.split('id="show_discover"', 1)[1].split("</setting>", 1)[0]
        assert "<default>false</default>" in discover_setting
        assert 'id="show_top_picks"' not in settings
        for setting_id in ("discover_config_id", "discover_config_viewer"):
            block = settings.split(f'id="{setting_id}"', 1)[1].split("</setting>", 1)[0]
            assert "<level>4</level>" in block
            assert "<hidden>true</hidden>" in block

        text = STRINGS_PO.read_text(encoding="utf-8")
        assert 'msgctxt "#30322"\nmsgid "Discover"' in text
        assert 'msgid "Show Discover on the main menu."' in text
        assert "Top Picks" not in text


def _patch_messages(ui):
    show_error = MagicMock()
    show_notification = MagicMock()
    ui.show_error = show_error
    ui.show_notification = show_notification
    return show_error, show_notification
