"""Open Discover and compare it with Angel.

Nothing is played. Coming Soon, In Theaters, and Cast Your Vote are not
opened. Folder settings are put back when the check ends.
"""

import os

from angel_read import graphql
from discover_expect import (
    config_difference,
    find_row,
    first_catalog_title,
    list_difference,
    menu_order_problem,
    page_difference,
    row_at,
    unavailable_sentence,
)
from listing import ROOT, directory, plugin_url, public_error, rows, video_addon
from runner import register

_DOCUMENTS = {}


@register("discover-order")
def discover_order(kodi):
    """Discover is the main-menu row directly after Dry Bar Comedy Specials."""
    addon = video_addon()
    saved = {}
    try:
        for setting in ("show_specials", "show_discover"):
            saved[setting] = addon.getSettingBool(setting)
            addon.setSettingBool(setting, True)
        files, error = directory(kodi, ROOT)
        if error:
            kodi.check("discover-order", False, "Kodi did not open the main menu. " + error)
            return
        problem = menu_order_problem(rows(files))
        if problem:
            kodi.check("discover-order", False, problem)
            return
        kodi.check("discover-order", True, "Discover is the row after Dry Bar Comedy Specials.")
    except Exception as exc:
        kodi.check("discover-order", False, public_error(exc))
    finally:
        _restore(kodi, "discover-order", addon, saved)


@register("discover-rows")
def discover_rows(kodi):
    """The Discover folder lists Angel's rows, in Angel's order."""
    try:
        listed, expected, error = _listed(kodi)
        if error:
            kodi.check("discover-rows", False, error)
            return
        problem = config_difference(listed, expected)
        count = len(expected)
        if count == 0:
            detail = "Discover has no rows right now."
        else:
            detail = f"Discover listed {count} rows in Angel's order."
        _pass_or_fail(kodi, "discover-rows", problem, detail)
    except Exception as exc:
        kodi.check("discover-rows", False, public_error(exc))


@register("discover-standard")
def discover_standard(kodi):
    """One ordinary rail matches Angel, including the next page."""
    _rail_check(
        kodi,
        "discover-standard",
        False,
        "query_discoverRail.graphql",
        "discoverRail",
        "rail",
        True,
        "Angel did not include an ordinary rail.",
    )


@register("discover-top10")
def discover_top10(kodi):
    """One Top 10 rail keeps Angel's positions, including the next page."""
    _rail_check(
        kodi,
        "discover-top10",
        True,
        "query_discoverRail.graphql",
        "discoverRail",
        "rail",
        True,
        "Angel did not include a Top 10 rail.",
    )


@register("discover-banners")
def discover_banners(kodi):
    """The banner row matches Angel, and the first title screen opens."""
    name = "discover-banners"
    try:
        listed, expected, error = _listed(kodi)
        if error:
            kodi.check(name, False, error)
            return
        _index, item = find_row(expected, "banners")
        if item is None:
            kodi.check(name, True, "Angel did not include a banner row.")
            return
        link = row_at(listed, _index, item.get("title"))
        if link is None:
            kodi.check(name, False, "Kodi did not list the banner row.")
            return
        files, error = directory(kodi, link["file"])
        if error:
            kodi.check(name, False, f"Kodi did not open {link['label']}. " + error)
            return
        opened_rows = rows(files)
        problem, detail = _compare_open_page(
            kodi,
            opened_rows,
            link,
            item.get("id"),
            "query_recommendationBannerRail.graphql",
            "recommendationBannerRail",
            False,
        )
        if problem:
            kodi.check(name, False, problem)
            return
        title_problem, title_name = _open_title(kodi, opened_rows)
        if title_problem:
            kodi.check(name, False, title_problem)
            return
        if title_name:
            detail = f"{detail} Opened {title_name}."
        else:
            detail = f"{detail} The row had no movie, series, or special to open."
        kodi.check(name, True, detail)
    except Exception as exc:
        kodi.check(name, False, public_error(exc))


@register("discover-continue")
def discover_continue(kodi):
    """The Continue Watching row inside Discover matches the main-menu list."""
    _linked_folder(
        kodi,
        "discover-continue",
        "continue",
        "continue_watching_menu",
        "show_continue_watching",
        "Continue Watching",
    )


@register("discover-watchlist")
def discover_watchlist(kodi):
    """The Watchlist row inside Discover matches the main-menu list."""
    _linked_folder(
        kodi,
        "discover-watchlist",
        "watchlist",
        "watchlist_menu",
        "show_watchlist",
        "Watchlist",
    )


@register("discover-unavailable")
def discover_unavailable(kodi):
    """Coming Soon, In Theaters, and Cast Your Vote are left unopened."""
    name = "discover-unavailable"
    try:
        listed, expected, error = _listed(kodi)
        if error:
            kodi.check(name, False, error)
            return
        problem = config_difference(listed, expected)
        if problem:
            kodi.check(name, False, problem)
            return
        labels = []
        for index, item in enumerate(expected):
            if item.get("kind") != "unavailable":
                continue
            row = listed[index]
            if row.get("action") != "discover_unavailable":
                kodi.check(
                    name, False, f"{item.get('title')} opens {row.get('action') or 'nothing'}."
                )
                return
            labels.append(item.get("title"))
        if not labels:
            kodi.check(name, True, unavailable_sentence([]))
            return
        kodi.check(name, True, unavailable_sentence(labels))
    except Exception as exc:
        kodi.check(name, False, public_error(exc))


def _rail_check(kodi, name, top10, filename, key, kind, numbered, missing):
    try:
        listed, expected, error = _listed(kodi)
        if error:
            kodi.check(name, False, error)
            return
        index, item = find_row(expected, kind, top10=top10)
        if item is None:
            kodi.check(name, True, missing)
            return
        link = row_at(listed, index, item.get("title"))
        if link is None:
            kodi.check(name, False, "Kodi did not list that Discover row.")
            return
        files, error = directory(kodi, link["file"])
        if error:
            kodi.check(name, False, f"Kodi did not open {link['label']}. " + error)
            return
        problem, detail = _compare_open_page(
            kodi, rows(files), link, item.get("id"), filename, key, numbered
        )
        _pass_or_fail(kodi, name, problem, detail)
    except Exception as exc:
        kodi.check(name, False, public_error(exc))


def _compare_open_page(kodi, opened_rows, link, rail_id, filename, key, numbered):
    page, error = _angel_page(filename, key, rail_id, None, 1, numbered)
    if error:
        return error, ""
    action = link.get("action")
    problem = page_difference(opened_rows, page, action, rail_id, numbered)
    if problem:
        return problem, ""
    count = len(page.get("items") or [])
    detail = f"{link.get('label')} listed {count} titles."
    if not _page_has_next(page):
        return "", detail
    more = opened_rows[-1]
    files, error = directory(kodi, more.get("file"))
    if error:
        return "Kodi did not open the next page. " + error, ""
    start = page.get("next_start") if numbered else 1
    if not isinstance(start, int) or isinstance(start, bool):
        start = 1
    next_page, error = _angel_page(filename, key, rail_id, page.get("end_cursor"), start, numbered)
    if error:
        return error, ""
    problem = page_difference(rows(files), next_page, action, rail_id, numbered)
    if problem:
        return problem, ""
    return "", detail + " The next page matches."


def _open_title(kodi, opened_rows):
    title = first_catalog_title(opened_rows)
    if title is None:
        return "", ""
    opened, error = directory(kodi, title["file"])
    if error:
        return f"Kodi did not open {title['label']}. " + error, ""
    if not rows(opened):
        return f"{title['label']} opened and had no rows.", ""
    return "", title["label"]


def _linked_folder(kodi, name, kind, action, setting, label):
    addon = video_addon()
    saved = None
    try:
        problem = _same_folder(kodi, kind, action, label)
        if problem is None:
            kodi.check(name, True, f"Angel did not include {label}.")
            return
        if problem:
            kodi.check(name, False, problem)
            return
        saved = addon.getSettingBool(setting)
        addon.setSettingBool(setting, False)
        problem = _same_folder(kodi, kind, action, label)
        if problem is None:
            kodi.check(
                name,
                False,
                f"{label} was hidden inside Discover while its main menu setting was off.",
            )
            return
        if problem:
            kodi.check(name, False, problem)
            return
        kodi.check(
            name,
            True,
            f"{label} inside Discover matches the main menu list while that setting is off.",
        )
    except Exception as exc:
        kodi.check(name, False, public_error(exc))
    finally:
        if saved is not None:
            _restore(kodi, name, addon, {setting: saved})


def _same_folder(kodi, kind, action, label):
    """Return None when Angel left the row out, or a sentence when it differs."""
    listed, expected, error = _listed(kodi)
    if error:
        return error
    index, item = find_row(expected, kind)
    if item is None:
        return None
    row = row_at(listed, index, item.get("title"))
    if row is None or row.get("action") != action:
        return f"Kodi did not list {label} inside Discover."
    files, error = directory(kodi, row["file"])
    if error:
        return f"Kodi did not open {label} from Discover. " + error
    main, error = directory(kodi, plugin_url(action=action))
    if error:
        return f"Kodi did not open {label}. " + error
    return list_difference(rows(files), rows(main))


def _listed(kodi):
    """Return (kodi rows, Angel rows, error). Angel rows use the id Kodi saved."""
    files, error = directory(kodi, plugin_url(action="discover_menu"))
    if error:
        return None, None, "Kodi did not open Discover. " + error
    config_id = _setting_text("discover_config_id")
    if not config_id:
        return None, None, "Discover did not save a list id."
    expected, error = _config_rows(config_id)
    if error:
        return None, None, error
    return rows(files), expected, ""


def _config_rows(config_id):
    parser = _parser()
    collected = []
    after = None
    seen = set()
    query = _document("query_getDiscoverConfig.graphql")
    for _ in range(parser.MAX_CONFIG_PAGES):
        data, error = graphql(
            query, {"id": config_id, "first": parser.DISCOVER_PAGE_SIZE, "after": after}
        )
        if error:
            return None, error
        page = parser.parse_config_page(data.get("getDiscoverConfig"))
        if page is None:
            return None, "Angel did not return the Discover list."
        collected.extend(page["rows"])
        if page.get("has_next") is not True:
            return collected, ""
        cursor = page.get("end_cursor")
        if not isinstance(cursor, str) or not cursor or cursor in seen:
            return None, "Angel did not finish the Discover list."
        seen.add(cursor)
        after = cursor
    return None, "Angel did not finish the Discover list."


def _angel_page(filename, key, rail_id, after, start, numbered):
    parser = _parser()
    data, error = graphql(
        _document(filename),
        {"railId": rail_id, "first": parser.RAIL_PAGE_SIZE, "after": after},
    )
    if error:
        return None, error
    payload = data.get(key)
    if key == "recommendationBannerRail":
        page = parser.parse_banner_page(payload)
    elif numbered:
        page = parser.parse_rail_page(payload, start)
    else:
        page = parser.parse_recommendation_page(payload, start)
    if page is None:
        return None, "Angel did not return that list."
    return page, ""


def _page_has_next(page):
    cursor = page.get("end_cursor") if isinstance(page, dict) else None
    return (
        isinstance(page, dict)
        and page.get("has_next") is True
        and isinstance(cursor, str)
        and bool(cursor)
    )


def _document(filename):
    cached = _DOCUMENTS.get(filename)
    if cached:
        return cached
    text = _read_graphql(filename)
    if "...DiscoverTitle" in text and "fragment DiscoverTitle" not in text:
        text += "\n" + _read_graphql("fragment_DiscoverTitle.graphql")
    _DOCUMENTS[filename] = text
    return text


def _read_graphql(filename):
    import xbmcvfs  # type: ignore

    root = xbmcvfs.translatePath(video_addon().getAddonInfo("path"))
    path = os.path.join(root, "resources", "lib", "angel_graphql", filename)
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def _parser():
    import sys

    import xbmcvfs  # type: ignore

    root = xbmcvfs.translatePath(video_addon().getAddonInfo("path"))
    lib = os.path.join(root, "resources", "lib")
    if lib not in sys.path:
        sys.path.insert(0, lib)
    import discover

    return discover


def _setting_text(key):
    try:
        value = video_addon().getSettingString(key)
    except Exception:
        return ""
    if isinstance(value, str):
        return value.strip()
    return ""


def _restore(kodi, name, addon, saved):
    problems = []
    for setting, value in saved.items():
        try:
            addon.setSettingBool(setting, bool(value))
        except Exception as exc:
            problems.append(f"Could not put {setting} back. " + public_error(exc))
    if problems:
        kodi.check(name, False, " ".join(problems))


def _pass_or_fail(kodi, name, problem, detail):
    if problem:
        kodi.check(name, False, problem)
        return
    kodi.check(name, True, detail)
