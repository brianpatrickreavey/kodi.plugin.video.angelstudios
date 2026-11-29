"""A run can be one condition, a bundle, or every condition."""

import sys
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parents[2] / "dev/script.angelstudios.integration-testing/resources/lib")
)

from notices import step_notice  # noqa: E402
from selection import (  # noqa: E402
    AUTH,
    CATALOG,
    CONTINUE,
    DISCOVER,
    FOLDERS,
    GUILD,
    LEAVES,
    MAINTENANCE,
    PARENTAL,
    PARENTAL_SAVE,
    PLAYBACK,
    SIGNED_OUT,
    TITLE_TAGS,
    WATCHLIST,
    expand,
    run_order,
)


def test_one_condition_is_that_condition_only():
    assert expand("captions-spanish") == ["captions-spanish"]


def test_every_run_refreshes_sign_in_first():
    assert run_order("captions-spanish") == ["sign-in", "captions-spanish"]
    assert run_order("all") == ["sign-in"] + list(LEAVES)
    assert run_order("sign-in") == ["sign-in"]


def test_sign_in_is_not_a_watched_play():
    assert expand("all") == list(LEAVES)
    assert expand("sign-in") == []


def test_preferences_bundle_includes_spanish():
    assert expand("preferences") == ["captions-none", "captions-spanish", "captions-forced-only"]


def test_captions_bundle_is_the_tuttle_conditions():
    assert expand("captions") == [
        "captions-english",
        "captions-off",
        "captions-none",
        "captions-spanish",
        "captions-forced-only",
    ]


def test_hearing_impaired_bundle_is_the_pair():
    assert expand("hearing-impaired") == ["hearing-impaired-on", "hearing-impaired-off"]


def test_all_runs_every_leaf_once():
    selected = expand("all")
    assert selected == list(LEAVES)
    assert len(selected) == len(set(selected))


def test_unknown_name_is_rejected():
    assert expand("captions-spain") is None


def test_watchlist_is_not_part_of_the_caption_run():
    assert expand("watchlist") == list(WATCHLIST)
    assert run_order("watchlist") == ["sign-in"] + list(WATCHLIST)
    assert expand("watchlist-matches") == ["watchlist-matches"]
    assert "watchlist-matches" not in expand("all")
    assert "watchlist-add-remove" not in expand("all")


def test_guild_is_not_part_of_the_caption_run():
    assert expand("guild") == list(GUILD)
    assert run_order("guild") == ["sign-in"] + list(GUILD)
    assert expand("guild-menu") == ["guild-menu"]
    assert "guild-menu" not in expand("all")
    assert "guild-list" not in expand("all")


def test_other_bundles_are_not_part_of_the_caption_run():
    bundles = {
        "catalog": CATALOG,
        "folders": FOLDERS,
        "discover": DISCOVER,
        "continue": CONTINUE,
        "playback": PLAYBACK,
        "title-tags": TITLE_TAGS,
        "maintenance": MAINTENANCE,
        "auth": AUTH,
        "signed-out": SIGNED_OUT,
        "parental": PARENTAL,
        "parental-save": PARENTAL_SAVE,
    }
    caption_run = expand("all")
    for name, leaves in bundles.items():
        assert expand(name) == list(leaves)
        assert run_order(name) == ["sign-in"] + list(leaves)
        for leaf in leaves:
            assert leaf not in caption_run
            assert expand(leaf) == [leaf]


def test_step_notice_counts_this_run():
    title, message = step_notice(2, 3, "Spanish. Spanish captions should be on.")
    assert title == "Test 2 of 3"
    assert message == "2. Spanish. Spanish captions should be on."
