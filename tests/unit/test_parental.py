"""Parental-control choices, the dialog, and the GraphQL calls behind them."""

import os
from unittest.mock import MagicMock

import pytest
import xbmc
import xbmcgui

from resources.lib import parental
from resources.lib.angel_interface import AngelStudiosInterface
from resources.lib.parental_dialog import ParentalDialog, open_parental_dialog, open_settings_parental

_GRAPHQL = os.path.join(
    os.path.dirname(__file__),
    "../../plugin.video.angelstudios/resources/lib/angel_graphql",
)


def _item(**kwargs):
    base = {
        "id": "violence",
        "displayTitle": "Violence",
        "parentId": None,
        "skipped": False,
        "skippedCount": 0,
        "totalCount": 0,
        "occurrenceTotalCount": 0,
    }
    base.update(kwargs)
    return base


def _ready(items):
    return {
        "data": {"user": {"parentalControlPreferences": items}},
        "errors": [],
        "network": False,
    }


def test_leaf_choice_uses_the_skipped_flag():
    assert parental.row_choice(_item(skipped=True)) == "skip"
    assert parental.row_choice(_item(skipped=False)) == "allow"
    assert parental.row_choice(_item(skipped="true")) == "allow"


def test_parent_choice_uses_counts_and_mixed_is_not_saved():
    parent = _item(id="action", displayTitle="Action", totalCount=4, skippedCount=4, children=[_item()])
    assert parental.row_choice(parent) == "skip"
    parent["skippedCount"] = 0
    assert parental.row_choice(parent) == "allow"
    parent["skippedCount"] = 2
    assert parental.row_choice(parent) == "mixed"


def test_a_count_that_is_a_boolean_is_zero():
    assert parental.count_value(True) == 0
    assert parental.count_value(False) == 0
    assert parental.applied_counts([_item(skippedCount=True, totalCount=True)]) == (0, 0)


def test_player_count_uses_only_top_level_categories():
    preferences = [
        _item(id="action", skippedCount=1, totalCount=4),
        _item(id="blood", parentId="action", skippedCount=3, totalCount=9),
    ]
    assert parental.applied_counts(preferences) == (1, 4)
    assert parental.player_control_label(preferences) == "Parental Controls (1 of 4 applied.)"
    assert parental.player_control_label([_item(skippedCount=0, totalCount=4)]) == "Parental Controls"


def test_row_text_uses_the_display_title_and_occurrence_count():
    row = _item(displayTitle="Blood", occurrenceTotalCount=3, skipped=True)
    assert parental.row_text(row, 1) == "  Blood (3)  Skip"
    assert parental.row_text(_item(displayTitle="Gore", occurrenceTotalCount=0), 0) == "Gore  Allow"


def test_enter_turns_skip_into_allow_and_mixed_into_skip():
    assert parental.toggled_skipped("skip") is False
    assert parental.toggled_skipped("allow") is True
    assert parental.toggled_skipped("mixed") is True


def test_tree_drops_duplicates_and_keeps_orphans_and_cycles():
    preferences = [
        _item(id="a", displayTitle="A", parentId="b"),
        _item(id="a", displayTitle="Duplicate"),
        _item(id="b", displayTitle="B", parentId="a"),
        _item(id="orphan", displayTitle="Orphan", parentId="missing"),
        _item(id="child", displayTitle="Child", parentId="root"),
        _item(id="root", displayTitle="Root", totalCount=1, skippedCount=0),
    ]
    roots = parental.build_tree(preferences)
    ids = [node["id"] for node in roots]
    assert ids == ["a", "b", "orphan", "root"]
    assert [node["id"] for node in roots[-1]["children"]] == ["child"]
    assert all(node["children"] == [] for node in roots[:3])


def test_integer_category_ids_stay_in_the_list():
    tree = parental.build_tree(
        [
            {"id": 1, "displayTitle": "Language", "parentId": None, "skippedCount": 0, "totalCount": 1},
            {
                "id": 2,
                "displayTitle": "Profanity",
                "parentId": 1,
                "skipped": True,
                "occurrenceTotalCount": 3,
                "totalCount": 0,
            },
        ]
    )
    rows = parental.visible_rows(tree, {"1"})
    assert [row["id"] for row in rows] == ["1", "2"]
    assert rows[1]["text"].startswith("  Profanity (3)")
    assert parental.category_update_id("12") == 12
    assert parental.category_update_id(12) == 12
    assert parental.category_update_id("violence") == "violence"
    assert parental.category_update_id(True) is None


def test_expanding_a_name_shows_its_children():
    tree = parental.build_tree(
        [
            _item(id="root", displayTitle="Root", totalCount=1, skippedCount=0),
            _item(id="child", displayTitle="Child", parentId="root", skipped=True),
        ]
    )
    closed = parental.visible_rows(tree, set())
    opened = parental.visible_rows(tree, {"root"})
    assert [row["id"] for row in closed] == ["root"]
    assert [row["id"] for row in opened] == ["root", "child"]
    assert opened[1]["text"].startswith("  Child")
    assert opened[1]["choice"] == "skip"


def test_heading_prefers_the_project_name():
    assert parental.heading("Sound of Freedom", "The Title") == "Parental Controls For: Sound of Freedom"
    assert parental.heading("", "The Title") == "Parental Controls For: The Title"
    assert parental.heading(None, None) == "Parental Controls For:"


def test_english_availability_and_signed_out_errors():
    assert parental.includes_english(["en"]) is True
    assert parental.includes_english([]) is False
    assert parental.includes_english("en") is False
    assert parental.is_signed_out_error([{"message": "Not Authorized"}]) is True
    assert parental.is_signed_out_error([{"message": "nope", "extensions": {"code": "UNAUTHENTICATED"}}]) is True
    assert parental.is_signed_out_error([{"message": "timeout"}]) is False
    assert parental.is_preference_warning("Language not supported") is True
    assert parental.is_preference_warning("category not_found") is True
    assert parental.is_preference_warning("down") is False


def test_catalog_session_stays_h264_without_a_resolution_cap():
    payload = parental.catalog_session_input("title-1")
    args = payload["input"]["streamingArgs"]
    assert payload["input"]["contentId"] == "title-1"
    assert payload["input"]["supportsStitching"] is True
    assert args["segmentFormat"] == "M4S"
    assert args["maxH264Level"] == "LEVEL_4_1"
    assert args["maxHevcLevel"] == "LEVEL_0"
    assert args["maxAudioChannels"] == "CHANNELS_2"
    assert args["drmType"] == "WIDEVINE_L3"
    assert "maxResolution" not in args
    assert "CHANNEL_2" not in args.values()
    assert "L3" not in args.values()


def test_manifest_type_comes_from_the_path_only():
    assert parental.manifest_type_for_url("https://cdn.example/a/playlist.m3u8?token=1") == "hls"
    assert parental.manifest_type_for_url("https://cdn.example/a/stream.mpd") == "mpd"
    assert parental.manifest_type_for_url("https://cdn.example/a/stream") == "mpd"
    assert parental.manifest_type_for_url("") == "mpd"


def test_session_result_requires_an_address_and_ignores_errors():
    url = "https://cdn.example/session.mpd"
    found = parental.session_from_result(
        {
            "data": {
                "createStreamingSession": {
                    "url": url,
                    "drmRequired": True,
                    "drmLicenseUrl": "https://license.example",
                    "drmCertificateUrl": "https://cert.example",
                }
            },
            "errors": [],
            "network": False,
        }
    )
    assert found["url"] == url
    assert found["drm_required"] is True
    assert parental.session_from_result({"network": True}) is None
    assert parental.session_from_result({"errors": [{"message": "no"}], "data": {}}) is None


def test_load_and_save_results():
    view = parental.load_view(_ready([_item()]))
    assert view["state"] == "ready"
    assert parental.load_view(_ready([]))["state"] == "empty"
    failed = parental.load_view({"network": True})
    assert failed["message"] == parental.LOAD_FAILED
    assert failed["detail"] == parental.LOAD_FAILED_DETAIL
    signed_out = {"errors": [{"extensions": {"code": "UNAUTHENTICATED"}}], "network": False}
    assert parental.load_view(signed_out)["state"] == "error"
    assert parental.save_outcome({"network": True}) == "revert"
    assert parental.save_outcome(signed_out) == "signed_out"
    assert parental.save_outcome({"errors": [{"message": "down"}], "network": False}) == "revert"
    assert parental.save_outcome(
        {"data": {"updateParentalControlPreferences": []}, "errors": [], "network": False}
    ) == ("saved")


def test_a_failed_refetch_cascades_the_saved_choice():
    preferences = [
        _item(id="root", displayTitle="Root", totalCount=1, skippedCount=0),
        _item(id="child", displayTitle="Child", parentId="root", skipped=False, occurrenceTotalCount=4),
    ]
    panel = parental.Panel(player=True, project_name="Sound of Freedom", title_name="Ignored")
    panel.show_load(_ready(preferences))
    assert [row["id"] for row in panel.visible()] == ["root"]

    def refetch():
        return {"network": True}

    outcome = panel.apply_save(
        {
            "data": {
                "updateParentalControlPreferences": [
                    {"id": "root", "skipped": True, "skippedCount": 1, "totalCount": 1}
                ]
            },
            "errors": [],
            "network": False,
        },
        "root",
        True,
        refetch,
    )
    assert outcome == "saved"
    assert panel.changed is True
    child = parental.find_node(panel.tree, "child")
    assert child["skipped"] is True
    assert child["occurrenceTotalCount"] == 4
    assert parental.row_choice(parental.find_node(panel.tree, "root")) == "skip"
    assert panel.heading_text() == "Parental Controls For: Sound of Freedom"


def test_a_saved_row_stays_pending_when_it_is_changed_back():
    panel = parental.Panel()
    panel.show_load(
        _ready(
            [
                _item(id="a", displayTitle="A", skipped=False),
                _item(id="b", displayTitle="B", skipped=False),
            ]
        )
    )
    panel.focus_id = "a"
    assert panel.toggle_choice() is True
    panel.focus_id = "b"
    assert panel.toggle_choice() is True
    panel.mark_saved("a")
    panel.focus_id = "a"
    assert panel.toggle_choice() is True
    assert parental.row_choice(parental.find_node(panel.tree, "a")) == "allow"
    assert panel.pending_updates() == [("b", True), ("a", False)]
    assert panel.restart is False


def test_a_mixed_parent_keeps_the_child_the_cascade_changed():
    panel = parental.Panel()
    panel.show_load(
        _ready(
            [
                _item(id="root", displayTitle="Root", totalCount=3, skippedCount=1),
                _item(id="a", displayTitle="A", parentId="root", skipped=True),
                _item(id="b", displayTitle="B", parentId="root", skipped=False),
                _item(id="c", displayTitle="C", parentId="root", skipped=False),
            ]
        )
    )
    panel.focus_id = "root"
    assert panel.activate_focused() is True
    assert panel.activate_focused() is True
    panel.focus_id = "b"
    assert panel.activate_focused() is True
    assert parental.row_choice(parental.find_node(panel.tree, "root")) == "mixed"
    assert parental.row_choice(parental.find_node(panel.tree, "c")) == "skip"
    assert panel.pending_updates() == [("root", True), ("b", False)]

    panel.focus_id = "c"
    assert panel.activate_focused() is True
    assert panel.pending_updates() == []


def test_a_finished_save_keeps_the_new_count_when_the_reload_fails():
    panel = parental.Panel()
    panel.show_load(_ready([_item(id="action", displayTitle="Action", skippedCount=0, totalCount=4)]))
    panel.focus_id = "action"
    assert panel.toggle_choice() is True
    panel.mark_saved("action")
    panel.finish_save(lambda: {"network": True})
    assert panel.restart is True
    assert panel.control_label() == "Parental Controls (4 of 4 applied.)"
    assert panel.pending_updates() == []


def test_enter_keeps_edits_until_the_row_matches_what_was_loaded():
    panel = parental.Panel()
    panel.show_load(
        _ready(
            [
                _item(id="root", displayTitle="Root", totalCount=2, skippedCount=0),
                _item(id="a", displayTitle="A", parentId="root", skipped=False),
                _item(id="b", displayTitle="B", parentId="root", skipped=False),
            ]
        )
    )
    assert [row["value"] for row in panel.visible()] == ["Allow"]
    panel.focus_id = "root"
    assert panel.activate_focused() is True
    assert [row["id"] for row in panel.visible()] == ["all:root", "a", "b"]
    assert panel.activate_focused() is True
    assert [row["value"] for row in panel.visible()] == ["Skip", "Skip", "Skip"]
    assert panel.pending_updates() == [("root", True)]

    panel.focus_id = "a"
    assert panel.activate_focused() is True
    assert parental.row_choice(parental.find_node(panel.tree, "root")) == "mixed"
    assert panel.pending_updates() == [("root", True), ("a", False)]

    panel.focus_id = "all:root"
    assert panel.activate_focused() is True
    assert panel.pending_updates() == [("root", True)]
    assert parental.row_choice(parental.find_node(panel.tree, "a")) == "skip"

    panel.activate_focused()
    assert panel.pending_updates() == []
    assert panel.back_page() is True
    assert [row["id"] for row in panel.visible()] == ["root"]


def test_enter_changes_the_word_on_a_counted_row_with_no_children():
    panel = parental.Panel()
    panel.show_load(
        _ready(
            [
                _item(id="dialogue", displayTitle="Dialogue", skipped=False, skippedCount=0, totalCount=3),
                _item(id="body", displayTitle="Body Parts", skipped=True, skippedCount=2, totalCount=2),
            ]
        )
    )
    assert [row["value"] for row in panel.visible()] == ["Allow", "Skip"]
    panel.focus_id = "dialogue"
    assert panel.activate_focused() is True
    assert [row["value"] for row in panel.visible()] == ["Skip", "Skip"]
    assert panel.pending_updates() == [("dialogue", True)]
    assert panel.activate_focused() is True
    assert [row["value"] for row in panel.visible()] == ["Allow", "Skip"]
    assert panel.pending_updates() == []

    panel.focus_id = "body"
    assert panel.activate_focused() is True
    assert parental.row_choice(parental.find_node(panel.tree, "body")) == "allow"
    assert panel.pending_updates() == [("body", False)]


def test_enter_on_all_changes_counted_children():
    panel = parental.Panel()
    panel.show_load(
        _ready(
            [
                _item(id="kissing", displayTitle="Kissing", totalCount=2, skippedCount=0),
                _item(
                    id="mild",
                    displayTitle="Mild",
                    parentId="kissing",
                    skipped=False,
                    skippedCount=0,
                    totalCount=2,
                ),
                _item(
                    id="passion",
                    displayTitle="Passion",
                    parentId="kissing",
                    skipped=False,
                    skippedCount=0,
                    totalCount=1,
                ),
            ]
        )
    )
    panel.focus_id = "kissing"
    assert panel.activate_focused() is True
    panel.focus_id = "mild"
    assert panel.activate_focused() is True
    assert [row["value"] for row in panel.visible()] == ["Mixed", "Skip", "Allow"]
    panel.focus_id = "all:kissing"
    assert panel.activate_focused() is True
    assert [row["value"] for row in panel.visible()] == ["Skip", "Skip", "Skip"]
    assert panel.pending_updates() == [("kissing", True)]


def test_mixed_switches_to_skip_and_a_second_enter_does_not_restore_it():
    panel = parental.Panel()
    panel.show_load(
        _ready(
            [
                _item(id="root", displayTitle="Root", totalCount=2, skippedCount=1),
                _item(id="a", displayTitle="A", parentId="root", skipped=True),
                _item(id="b", displayTitle="B", parentId="root", skipped=False),
            ]
        )
    )
    panel.focus_id = "root"
    assert parental.row_choice(panel.tree[0]) == "mixed"
    panel.toggle_choice()
    assert parental.row_choice(panel.tree[0]) == "skip"
    panel.toggle_choice()
    assert parental.row_choice(panel.tree[0]) == "allow"
    assert panel.pending_updates() == [("root", False)]


def test_a_signed_out_save_does_not_change_the_row():
    panel = parental.Panel()
    panel.show_load(_ready([_item(skipped=False)]))
    outcome = panel.apply_save(
        {"errors": [{"message": "Not Authorized"}], "network": False},
        "violence",
        True,
        lambda: _ready([_item(skipped=True)]),
    )
    assert outcome == "signed_out"
    assert panel.changed is False
    assert parental.row_choice(panel.tree[0]) == "allow"


def test_graphql_documents_omit_the_session_address_fields_we_do_not_use():
    session = open(os.path.join(_GRAPHQL, "query_createStreamingSession.graphql"), encoding="utf-8").read()
    preferences = open(os.path.join(_GRAPHQL, "query_getSkipCategoryPreferences.graphql"), encoding="utf-8").read()
    update = open(os.path.join(_GRAPHQL, "query_updateSkipCategoryPreferences.graphql"), encoding="utf-8").read()
    assert "vmapUrl" not in session
    assert "createStreamingSession" in session
    assert "contentId: $id" in preferences
    assert "updateSkipCategoryPreferences" in update
    assert "updateParentalControlPreferences" in update


def test_settings_action_is_under_general():
    root = os.path.join(os.path.dirname(__file__), "../../plugin.video.angelstudios")
    settings = open(os.path.join(root, "resources/settings.xml"), encoding="utf-8").read()
    strings = open(
        os.path.join(root, "resources/language/resource.language.en_gb/strings.po"),
        encoding="utf-8",
    ).read()
    assert 'id="parental_controls"' in settings
    assert "action=parental_controls" in settings
    assert 'msgid "Parental Controls"' in strings
    assert "Skip or allow categories for this Angel account." in strings
    assert 'msgid "Request timeout"' in strings
    assert "How long one Angel request may take." in strings
    general, _, advanced = settings.partition('<category id="advanced"')
    assert 'id="request_timeout"' not in general
    assert 'id="request_timeout"' in advanced


def test_parental_dialog_arrows_move_between_the_list_and_the_buttons():
    root = os.path.join(os.path.dirname(__file__), "../../plugin.video.angelstudios")
    xml = open(
        os.path.join(root, "resources/skins/Default/1080i/ParentalControls.xml"),
        encoding="utf-8",
    ).read()
    assert "<defaultcontrol>200</defaultcontrol>" in xml
    assert "<ondown>400</ondown>" in xml
    assert "<onup>302</onup>" in xml
    assert "<onright>401</onright>" in xml
    assert "<onleft>400</onleft>" in xml
    assert "<onup>200</onup>" in xml
    assert "Enter switches Skip and Allow." in xml
    assert 'id="104"' in xml
    assert xml.count("<texturefocus") >= 3
    assert xml.count("<texturenofocus") >= 3
    assert 'allowhiddenfocus="true"' in xml
    assert "ListItem.Property(choice)" not in xml
    assert 'id="300"' not in xml
    assert 'id="301"' not in xml


def _interface():
    auth = MagicMock()
    auth.session_store.get_token.return_value = "mock-jwt-token"
    auth.validate_session.return_value = True
    interface = AngelStudiosInterface(auth_core=auth, logger=MagicMock())
    interface.session = MagicMock()
    interface.session.headers = {"Authorization": "Bearer mock-jwt-token"}
    interface._load_query = MagicMock(return_value="query Test { user { id } }")
    return interface


def test_preference_save_sends_a_numeric_category_id_as_an_integer():
    interface = _interface()
    interface._graphql_result = MagicMock(return_value={"data": {}, "errors": [], "network": False})
    interface.update_parental_preference("12", True)
    updates = interface._graphql_result.call_args[0][1]["updates"]
    assert updates == [{"categoryId": 12, "skipped": True}]
    assert interface.update_parental_preference(True, False)["errors"]


def test_preference_read_omits_a_missing_title_id():
    interface = _interface()
    interface._graphql_result = MagicMock(return_value=_ready([]))
    interface.fetch_parental_preferences(None)
    variables = interface._graphql_result.call_args[0][1]
    assert variables == {"language": "en"}
    interface.fetch_parental_preferences("title-1")
    assert interface._graphql_result.call_args[0][1]["id"] == "title-1"


def test_graphql_result_does_not_log_the_session_address():
    interface = _interface()
    secret = "https://cdn.example/secret-session.mpd"
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = {"data": {"createStreamingSession": {"url": secret}}}
    interface.session.post.return_value = response
    interface.auth_core.ensure_valid_session.side_effect = Exception("signed out")

    result = interface._graphql_result("createStreamingSession", {"input": {}}, require_auth=True)

    assert result["data"]["createStreamingSession"]["url"] == secret
    assert "Authorization" not in interface.session.headers
    for method in ("error", "info", "debug", "warning"):
        for call in getattr(interface.log, method).call_args_list:
            assert secret not in str(call)


def test_a_language_warning_is_not_an_authentication_error():
    interface = _interface()
    response = MagicMock()
    response.json.return_value = {"errors": [{"message": "language not supported"}]}
    interface.session.post.return_value = response
    result = interface._graphql_result("getSkipCategoryPreferences", {"language": "en"})
    assert result["network"] is False
    assert result["errors"][0]["message"] == "language not supported"
    interface.log.warning.assert_any_call(
        "GraphQL warning for operation 'getSkipCategoryPreferences': language not supported"
    )


def test_availability_returns_language_codes_only():
    interface = _interface()
    interface._graphql_result = MagicMock(
        return_value={
            "data": {"getContent": {"parentalControlAvailability": ["en", 1, None]}},
            "errors": [],
            "network": False,
        }
    )
    assert interface.parental_availability("title-1") == ["en"]
    interface._graphql_result.return_value = {"network": True}
    assert interface.parental_availability("title-1") == []


def _home(monkeypatch):
    import xbmcgui

    store = {}
    home = MagicMock()
    home.setProperty.side_effect = lambda key, value: store.__setitem__(key, value)
    home.getProperty.side_effect = lambda key: store.get(key, "")
    home.clearProperty.side_effect = lambda key: store.pop(key, None)
    monkeypatch.setattr(xbmcgui, "Window", MagicMock(return_value=home))
    return store


def _ui(items):
    ui = MagicMock()
    ui.addon.getAddonInfo.return_value = "/addon"
    ui.angel_interface.fetch_parental_preferences.return_value = _ready(items)
    ui.angel_interface.update_parental_preference.return_value = {
        "data": {"updateParentalControlPreferences": []},
        "errors": [],
        "network": False,
    }
    return ui


def test_episode_dialog_loads_that_episode_and_saves_it(monkeypatch):
    _home(monkeypatch)
    ui = _ui([_item(id="violence", skipped=False)])
    dialog = open_parental_dialog(
        ui,
        player=False,
        content_id="episode-guid-1",
        project_name="Homestead",
        title_name="The Serpent Strikes",
    )
    ui.angel_interface.fetch_parental_preferences.assert_called_with("episode-guid-1")
    assert dialog.panel.player is False
    assert dialog.panel.heading_text() == "Parental Controls For: Homestead"
    dialog.onClick(200)
    dialog.onClick(400)
    ui.angel_interface.update_parental_preference.assert_called_with("violence", True, "episode-guid-1")


def test_settings_dialog_loads_without_a_title_id(monkeypatch):
    store = _home(monkeypatch)
    ui = _ui([_item(displayTitle="Violence")])
    dialog = open_settings_parental(ui)
    ui.angel_interface.fetch_parental_preferences.assert_called_with(None)
    assert dialog.panel.state == "ready"
    assert dialog.panel.player is False
    assert store[parental.PROP_STATE] == "ready"
    assert "Violence" in store[parental.PROP_ROWS]
    dialog.onAction(MagicMock(getId=MagicMock(return_value=10)))
    assert dialog._closed is True
    assert parental.PROP_STATE not in store


def _enter(dialog):
    """One Enter. Kodi follows the click with the Select action."""
    dialog.onClick(200)
    dialog.onAction(MagicMock(getId=MagicMock(return_value=7)))


def test_enter_toggles_a_row_and_save_writes_it(monkeypatch):
    _home(monkeypatch)
    ui = _ui([_item(id="violence", skipped=False)])
    saved = [_item(id="violence", skipped=True)]
    ui.angel_interface.fetch_parental_preferences.side_effect = [
        _ready([_item(id="violence", skipped=False)]),
        _ready(saved),
    ]
    dialog = open_settings_parental(ui)
    dialog.onClick(200)
    assert parental.row_choice(dialog.panel.tree[0]) == "skip"
    ui.angel_interface.update_parental_preference.assert_not_called()
    dialog.onAction(MagicMock(getId=MagicMock(return_value=1)))
    dialog.onAction(MagicMock(getId=MagicMock(return_value=2)))
    assert parental.row_choice(dialog.panel.tree[0]) == "skip"
    dialog.onClick(200)
    assert dialog.panel.pending_updates() == []
    dialog.onClick(400)
    ui.angel_interface.update_parental_preference.assert_not_called()
    assert dialog._closed is True
    assert dialog.panel.changed is False


def test_save_writes_a_parent_before_a_child_changed_after_it(monkeypatch):
    _home(monkeypatch)
    items = [
        _item(id="root", displayTitle="Root", totalCount=2, skippedCount=0),
        _item(id="child", displayTitle="Child", parentId="root", skipped=False),
        _item(id="other", displayTitle="Other", parentId="root", skipped=False),
    ]
    saved = [
        _item(id="root", displayTitle="Root", totalCount=2, skippedCount=1, skipped=True),
        _item(id="child", displayTitle="Child", parentId="root", skipped=False),
        _item(id="other", displayTitle="Other", parentId="root", skipped=True),
    ]
    ui = _ui(items)
    ui.angel_interface.fetch_parental_preferences.side_effect = [_ready(items), _ready(saved)]
    dialog = open_settings_parental(ui)
    _enter(dialog)
    _enter(dialog)
    dialog.panel.focus_id = "child"
    _enter(dialog)
    dialog.onClick(400)
    calls = ui.angel_interface.update_parental_preference.call_args_list
    assert [call.args[0] for call in calls] == ["root", "child"]
    assert [call.args[1] for call in calls] == [True, False]
    assert dialog.panel.changed is True
    assert dialog._closed is True


def test_a_failed_save_stays_open(monkeypatch):
    _home(monkeypatch)
    ui = _ui([_item(displayTitle="Violence", skipped=False)])
    dialog = open_parental_dialog(ui, player=True, content_id="title-1", project_name="Sound of Freedom")
    ui.angel_interface.fetch_parental_preferences.assert_called_with("title-1")
    assert dialog.panel.heading_text() == "Parental Controls For: Sound of Freedom"
    dialog.onClick(200)

    ui.angel_interface.update_parental_preference.return_value = {
        "errors": [{"message": "Not Authorized"}],
        "network": False,
    }
    dialog.onClick(400)
    ui.show_notification.assert_called_once_with(parental.SIGN_IN_AGAIN)
    assert dialog._closed is False
    assert dialog.panel.changed is False
    assert parental.row_choice(dialog.panel.tree[0]) == "skip"
    assert dialog.panel.pending_updates() == [("violence", True)]

    ui.angel_interface.update_parental_preference.return_value = {"network": True}
    ui.show_notification.reset_mock()
    dialog.onClick(400)
    ui.show_notification.assert_not_called()
    assert dialog._closed is False
    assert dialog.panel.changed is False


def test_discard_and_back_drop_edits(monkeypatch):
    _home(monkeypatch)
    ui = _ui([_item(id="violence", skipped=False)])
    dialog = open_parental_dialog(ui, player=True, content_id="title-1", title_name="Episode")
    dialog.onClick(200)
    yesno = MagicMock(return_value=False)
    monkeypatch.setattr(xbmcgui, "Dialog", MagicMock(return_value=MagicMock(yesno=yesno)))
    dialog.onClick(401)
    yesno.assert_not_called()
    ui.angel_interface.update_parental_preference.assert_not_called()
    assert dialog.panel.changed is False
    assert dialog._closed is True


def test_enter_and_space_switch_a_row_once(monkeypatch):
    _home(monkeypatch)
    ui = _ui([_item(id="violence", skipped=False)])
    dialog = open_settings_parental(ui)
    dialog.onClick(200)
    assert parental.row_choice(dialog.panel.tree[0]) == "skip"
    dialog.onClick(200)
    assert parental.row_choice(dialog.panel.tree[0]) == "skip"
    dialog.onAction(MagicMock(getId=MagicMock(return_value=7)))
    assert parental.row_choice(dialog.panel.tree[0]) == "skip"
    dialog.onAction(MagicMock(getId=MagicMock(return_value=12)))
    assert parental.row_choice(dialog.panel.tree[0]) == "allow"


def test_a_keypress_is_written_to_the_kodi_log(monkeypatch):
    _home(monkeypatch)
    ui = _ui([_item(id="violence", skipped=False)])
    dialog = open_settings_parental(ui)
    xbmc.log.reset_mock()
    dialog.onAction(MagicMock(getId=MagicMock(return_value=7), getButtonCode=MagicMock(return_value=61453)))
    logged = " ".join(str(call.args[0]) for call in xbmc.log.call_args_list if call.args)
    assert "Angel Studios: Parental: key action=7 button=61453" in logged
    assert "highlighted=" in logged


def test_enter_switches_a_row_when_nothing_has_focus(monkeypatch):
    """Enter still changes the highlighted row when Kodi could not focus the list."""
    _home(monkeypatch)
    ui = _ui([_item(id="violence", skipped=False)])
    dialog = open_settings_parental(ui)
    dialog.getFocusId = MagicMock(side_effect=RuntimeError("No control in this window has focus"))
    dialog.setFocusId = MagicMock()
    dialog.onAction(MagicMock(getId=MagicMock(return_value=7)))
    assert parental.row_choice(dialog.panel.tree[0]) == "skip"
    dialog.setFocusId.assert_called_with(200)
    dialog.onAction(MagicMock(getId=MagicMock(return_value=12)))
    assert parental.row_choice(dialog.panel.tree[0]) == "allow"


def test_enter_opens_a_group_when_nothing_has_focus(monkeypatch):
    _home(monkeypatch)
    items = [
        _item(id="root", displayTitle="Root", totalCount=1, skippedCount=0),
        _item(id="child", displayTitle="Child", parentId="root", skipped=False),
    ]
    ui = _ui(items)
    dialog = open_settings_parental(ui)
    dialog.getFocusId = MagicMock(side_effect=RuntimeError("No control in this window has focus"))
    dialog.onAction(MagicMock(getId=MagicMock(return_value=7)))
    assert dialog.panel.stack == ["root"]
    assert dialog._closed is False


def test_enter_on_save_does_not_switch_a_row(monkeypatch):
    _home(monkeypatch)
    ui = _ui([_item(id="violence", skipped=False)])
    dialog = open_settings_parental(ui)
    dialog.getFocusId = MagicMock(return_value=400)
    dialog.onAction(MagicMock(getId=MagicMock(return_value=7)))
    assert parental.row_choice(dialog.panel.tree[0]) == "allow"
    assert dialog._closed is False


def test_enter_updates_the_word_without_rebuilding_the_list(monkeypatch):
    _home(monkeypatch)

    class _Item:
        def __init__(self, label=""):
            self.label = label
            self.props = {}

        def setLabel(self, text):  # noqa: N802 - Kodi method name
            self.label = text

        def setProperty(self, key, value):  # noqa: N802 - Kodi method name
            self.props[key] = value

        def getProperty(self, key):  # noqa: N802 - Kodi method name
            return self.props.get(key, "")

    class _List:
        def __init__(self):
            self.items = []
            self.resets = 0
            self.selected = None

        def reset(self):
            self.resets += 1
            self.items = []

        def addItem(self, item):  # noqa: N802 - Kodi method name
            self.items.append(item)

        def selectItem(self, index):  # noqa: N802 - Kodi method name
            self.selected = index

        def size(self):
            return len(self.items)

        def getListItem(self, index):  # noqa: N802 - Kodi method name
            return self.items[index]

        def getSelectedPosition(self):  # noqa: N802 - Kodi method name
            return 0

    monkeypatch.setattr(xbmcgui, "ListItem", _Item)
    listing = _List()
    dialog = ParentalDialog(panel=parental.Panel())
    dialog.getControl = lambda control_id: listing if control_id == 200 else None
    dialog.loader = lambda: _ready([_item(id="violence", displayTitle="Violence", skipped=False)])
    dialog.onInit()
    assert listing.resets == 1
    assert "Allow" in listing.items[0].label
    dialog.onClick(200)
    assert listing.resets == 1
    assert "Skip" in listing.items[0].label
    dialog.onAction(MagicMock(getId=MagicMock(return_value=7)))
    assert "Skip" in listing.items[0].label


def test_opening_a_group_puts_the_highlight_back_on_the_list(monkeypatch):
    _home(monkeypatch)

    class _Item:
        def __init__(self, label=""):
            self.label = label
            self.props = {}

        def setLabel(self, text):  # noqa: N802 - Kodi method name
            self.label = text

        def setProperty(self, key, value):  # noqa: N802 - Kodi method name
            self.props[key] = value

        def getProperty(self, key):  # noqa: N802 - Kodi method name
            return self.props.get(key, "")

    class _List:
        def __init__(self):
            self.items = []

        def reset(self):
            self.items = []

        def addItem(self, item):  # noqa: N802 - Kodi method name
            self.items.append(item)

        def selectItem(self, index):  # noqa: N802 - Kodi method name
            return None

        def size(self):
            return len(self.items)

        def getListItem(self, index):  # noqa: N802 - Kodi method name
            return self.items[index]

        def getSelectedPosition(self):  # noqa: N802 - Kodi method name
            return 0

    monkeypatch.setattr(xbmcgui, "ListItem", _Item)
    listing = _List()
    dialog = ParentalDialog(panel=parental.Panel())
    dialog.getControl = lambda control_id: listing if control_id == 200 else None
    dialog.loader = lambda: _ready(
        [
            _item(id="root", displayTitle="Root", totalCount=1, skippedCount=0),
            _item(id="child", displayTitle="Child", parentId="root", skipped=False),
        ]
    )
    dialog.onInit()
    dialog.setFocusId = MagicMock()
    dialog.onClick(200)
    dialog.setFocusId.assert_called_with(200)
    dialog.setFocusId.reset_mock()
    dialog.panel.focus_id = "child"
    dialog.onClick(200)
    dialog.setFocusId.assert_not_called()


def test_back_from_a_group_returns_to_the_groups(monkeypatch):
    _home(monkeypatch)
    items = [
        _item(id="root", displayTitle="Root", totalCount=1, skippedCount=0),
        _item(id="child", displayTitle="Child", parentId="root", skipped=False),
    ]
    ui = _ui(items)
    dialog = open_settings_parental(ui)
    _enter(dialog)
    _enter(dialog)
    yesno = MagicMock(return_value=False)
    monkeypatch.setattr(xbmcgui, "Dialog", MagicMock(return_value=MagicMock(yesno=yesno)))
    dialog.onAction(MagicMock(getId=MagicMock(return_value=10)))
    yesno.assert_not_called()
    assert dialog._closed is False
    assert dialog.panel.stack == []
    assert dialog.panel.pending_updates() == [("root", True)]
    dialog.onAction(MagicMock(getId=MagicMock(return_value=10)))
    yesno.assert_called_once()
    assert dialog._closed is False


def test_back_asks_before_it_drops_unsaved_edits(monkeypatch):
    _home(monkeypatch)
    ui = _ui([_item(id="violence", skipped=False)])
    dialog = open_settings_parental(ui)
    dialog.onClick(200)
    yesno = MagicMock(return_value=False)
    monkeypatch.setattr(xbmcgui, "Dialog", MagicMock(return_value=MagicMock(yesno=yesno)))
    dialog.onAction(MagicMock(getId=MagicMock(return_value=10)))
    yesno.assert_called_once_with(
        parental.UNSAVED_HEADING,
        parental.UNSAVED,
        parental.KEEP_EDITING,
        parental.DISCARD,
    )
    assert dialog._closed is False
    assert dialog.panel.pending_updates() == [("violence", True)]
    ui.angel_interface.update_parental_preference.assert_not_called()

    yesno.side_effect = Exception("dialog failed")
    dialog.onAction(MagicMock(getId=MagicMock(return_value=110)))
    assert dialog._closed is False

    yesno.side_effect = None
    yesno.return_value = True
    dialog.onAction(MagicMock(getId=MagicMock(return_value=92)))
    assert dialog._closed is True
    assert dialog.panel.changed is False
    ui.angel_interface.update_parental_preference.assert_not_called()


def test_a_later_save_failure_keeps_the_earlier_update(monkeypatch):
    _home(monkeypatch)
    items = [_item(id="a", displayTitle="A"), _item(id="b", displayTitle="B")]
    ui = _ui(items)
    dialog = open_settings_parental(ui)
    _enter(dialog)
    dialog.panel.focus_id = "b"
    _enter(dialog)
    ui.angel_interface.update_parental_preference.side_effect = [
        {"data": {"updateParentalControlPreferences": []}, "errors": [], "network": False},
        {"network": True},
    ]
    dialog.onClick(400)
    assert dialog._closed is False
    assert dialog.panel.changed is True
    assert dialog.panel.restart is False
    assert dialog.panel.pending_updates() == [("b", True)]
    ui.angel_interface.update_parental_preference.side_effect = None
    ui.angel_interface.update_parental_preference.return_value = {
        "data": {"updateParentalControlPreferences": []},
        "errors": [],
        "network": False,
    }
    dialog.onClick(400)
    calls = ui.angel_interface.update_parental_preference.call_args_list
    assert [call.args[0] for call in calls] == ["a", "b", "b"]
    assert dialog._closed is True
    assert dialog.panel.restart is True


def test_the_player_save_button_says_save_and_watch(monkeypatch):
    _home(monkeypatch)
    labels = {}

    class _Control:
        def __init__(self, control_id):
            self.control_id = control_id

        def setLabel(self, text):  # noqa: N802 - Kodi method name
            labels[self.control_id] = text

        def reset(self):
            return None

        def addItem(self, item):  # noqa: N802 - Kodi method name
            return None

        def selectItem(self, index):  # noqa: N802 - Kodi method name
            return None

    dialog = ParentalDialog(panel=parental.Panel(player=True, project_name="Film"))
    dialog.getControl = lambda control_id: _Control(control_id)
    dialog.loader = lambda: _ready([_item()])
    dialog.onInit()
    assert labels[400] == parental.SAVE_AND_WATCH
    assert labels[401] == parental.DISCARD

    settings = ParentalDialog(panel=parental.Panel())
    settings.getControl = lambda control_id: _Control(control_id)
    settings.loader = lambda: _ready([_item()])
    settings.onInit()
    assert labels[400] == parental.SAVE


def test_try_again_reloads_after_a_failure(monkeypatch):
    store = _home(monkeypatch)
    ui = _ui([])
    ui.angel_interface.fetch_parental_preferences.side_effect = [
        {"network": True},
        _ready([_item(displayTitle="Language")]),
    ]
    dialog = ParentalDialog(panel=parental.Panel(), loader=lambda: ui.angel_interface.fetch_parental_preferences(None))
    dialog.loader = lambda: ui.angel_interface.fetch_parental_preferences(None)
    dialog.onInit()
    assert dialog.panel.state == "error"
    assert store[parental.PROP_MESSAGE].split("\n")[0] == parental.LOAD_FAILED
    dialog.onClick(302)
    assert dialog.panel.state == "ready"
    assert "Language" in store[parental.PROP_ROWS]


@pytest.mark.parametrize(
    "action_id",
    [10, 92, 110],
)
def test_back_closes_the_dialog(monkeypatch, action_id):
    _home(monkeypatch)
    dialog = ParentalDialog(panel=parental.Panel())
    dialog.loader = lambda: _ready([])
    dialog.onInit()
    yesno = MagicMock(return_value=False)
    monkeypatch.setattr(xbmcgui, "Dialog", MagicMock(return_value=MagicMock(yesno=yesno)))
    dialog.onAction(MagicMock(getId=MagicMock(return_value=action_id)))
    yesno.assert_not_called()
    assert dialog._closed is True
