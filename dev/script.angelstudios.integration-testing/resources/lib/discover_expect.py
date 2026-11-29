"""Compare a Kodi Discover directory with the rows Angel returned.

The Kodi check reads the directory. These functions decide whether that
directory is the same list. They do not call Angel or Kodi, and they do not
open a row.
"""

LOAD_MORE_LABEL = "[Load More...]"

_KIND_ACTIONS = {
    "continue": "continue_watching_menu",
    "watchlist": "watchlist_menu",
    "unavailable": "discover_unavailable",
    "rail": "discover_rail",
    "recommendations": "discover_recommendations",
    "banners": "discover_banners",
}
_TITLE_KEYS = ("content_type", "project_slug", "episode_guid", "season_id")


def find_row(expected, kind, top10=None):
    """Return (index, row) for the first matching Discover row.

    top10 True keeps a Top 10 rail. top10 False keeps every other rail.
    The pair is (None, None) when Angel did not include that row.
    """
    for index, item in enumerate(expected or []):
        if not isinstance(item, dict) or item.get("kind") != kind:
            continue
        if top10 is True and item.get("rail_type") != "TOP_10":
            continue
        if top10 is False and item.get("rail_type") == "TOP_10":
            continue
        return index, item
    return None, None


def row_at(listed, index, title):
    """Return the Kodi row at Angel's index when the label matches."""
    if not isinstance(index, int) or isinstance(index, bool):
        return None
    if index < 0 or index >= len(listed or []):
        return None
    row = listed[index]
    if not isinstance(row, dict) or row.get("label") != title:
        return None
    return row


def menu_order_problem(rows):
    """Return a sentence unless Discover is the row after Dry Bar.

    An empty string means the order is right.
    """
    specials = None
    for index, row in enumerate(rows or []):
        if row.get("label") == "Dry Bar Comedy Specials" and row.get("action") == "specials_menu":
            specials = index
            break
    if specials is None:
        return "Dry Bar Comedy Specials was not on the main menu."
    next_index = specials + 1
    if next_index >= len(rows):
        return "Discover was not on the main menu after Dry Bar Comedy Specials."
    row = rows[next_index]
    if row.get("label") == "Discover" and row.get("action") == "discover_menu":
        return ""
    shown = row.get("label") or "a blank row"
    return f"The row after Dry Bar Comedy Specials is {shown}."


def config_difference(rows, expected):
    """Return a sentence when the Discover folder is not Angel's row list.

    An empty string means the names, order, and links match.
    """
    listed = rows or []
    wanted = expected or []
    if len(listed) != len(wanted):
        return f"Kodi listed {len(listed)} Discover rows. Angel returned {len(wanted)}."
    for index, (row, item) in enumerate(zip(listed, wanted), start=1):
        title = item.get("title") if isinstance(item, dict) else ""
        if not isinstance(title, str):
            title = ""
        if row.get("label") != title:
            return f"Row {index} is {row.get('label')!r}. Angel returned {title!r}."
        if not isinstance(item, dict):
            return f"Row {index} is not a Discover row."
        problem = _row_link(index, row, item)
        if problem:
            return problem
    return ""


def page_difference(rows, page, action, rail_id, numbered):
    """Return a sentence when one opened row is not Angel's page.

    The last row may be Load More. An empty string means the page matches.
    """
    if not isinstance(page, dict) or not isinstance(page.get("items"), list):
        return "Angel did not return that list."
    items = page["items"]
    listed = list(rows or [])
    load_more = None
    if listed and _is_load_more(listed[-1], action):
        load_more = listed[-1]
        listed = listed[:-1]
    if len(listed) != len(items):
        return f"Kodi listed {len(listed)} titles. Angel returned {len(items)}."
    for index, (row, item) in enumerate(zip(listed, items), start=1):
        problem = _title_link(index, row, item)
        if problem:
            return problem
    has_next = _has_next(page)
    if has_next and load_more is None:
        return "Angel has another page. Kodi did not show Load More."
    if not has_next and load_more is not None:
        return "Kodi showed Load More. Angel has no next page."
    if load_more is None:
        return ""
    params = _params(load_more)
    if params.get("after") != page.get("end_cursor"):
        return "Load More does not open Angel's next page."
    if params.get("rail_id") != rail_id:
        return "Load More opens a different list."
    if numbered:
        start = page.get("next_start")
        if params.get("start") != str(start):
            return "Load More does not keep the Top 10 count."
        return ""
    if params.get("start"):
        return "Load More on this row keeps a count."
    return ""


def list_difference(rows, expected):
    """Return a sentence when two Kodi lists are not the same titles.

    An empty string means the names, order, and links match.
    """
    listed = rows or []
    wanted = expected or []
    if len(listed) != len(wanted):
        return f"Kodi listed {len(listed)} titles. The main menu list has {len(wanted)}."
    for index, (row, item) in enumerate(zip(listed, wanted), start=1):
        if row.get("label") != item.get("label") or row.get("action") != item.get("action"):
            return f"Title {index} does not match the main menu list."
        left = _params(row)
        right = _params(item)
        for key in _TITLE_KEYS:
            if left.get(key, "") != right.get(key, ""):
                return f"Title {index} does not match the main menu list."
    return ""


def first_catalog_title(rows):
    """Return the first movie, series, or special row. Episodes are left closed."""
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        if row.get("action") == "seasons_menu" and row.get("file"):
            return row
    return None


def unavailable_sentence(labels):
    """Say which not-available rows were present, and that none were opened."""
    names = [label for label in labels if isinstance(label, str) and label]
    if len(names) == 1:
        return f"{names[0]} points at the not-available list. It was not opened."
    if len(names) == 2:
        return f"{names[0]} and {names[1]} point at the not-available list. They were not opened."
    if not names:
        return "Angel did not include Coming Soon, In Theaters, or Cast Your Vote."
    head = ", ".join(names[:-1])
    tail = names[-1]
    return f"{head}, and {tail} point at the not-available list. They were not opened."


def _row_link(index, row, item):
    kind = item.get("kind")
    if kind == "featured":
        target = item.get("target")
        if not isinstance(target, dict):
            return f"Row {index} has no title."
        return _title_link(index, row, target)
    action = _KIND_ACTIONS.get(kind, "")
    if row.get("action") != action:
        opened = row.get("action") or "nothing"
        return f"Row {index} opens {opened}."
    if kind not in ("rail", "recommendations", "banners"):
        return ""
    params = _params(row)
    if params.get("rail_id") != item.get("id"):
        return f"Row {index} opens a different list."
    if kind != "banners" and params.get("start") != "1":
        return f"Row {index} does not start at position 1."
    return ""


def _title_link(index, row, item):
    label = item.get("label") if isinstance(item.get("label"), str) else ""
    if row.get("label") != label:
        return f"Title {index} is {row.get('label')!r}. Angel returned {label!r}."
    action = item.get("action") if isinstance(item.get("action"), str) else ""
    if row.get("action") != action:
        opened = row.get("action") or "nothing"
        return f"Title {index} opens {opened}."
    params = _params(row)
    for key in _TITLE_KEYS:
        wanted = item.get(key)
        if isinstance(wanted, str) and wanted and params.get(key) != wanted:
            return f"Title {index} opens a different title."
    return ""


def _is_load_more(row, action):
    return row.get("label") == LOAD_MORE_LABEL and row.get("action") == action


def _has_next(page):
    cursor = page.get("end_cursor")
    return page.get("has_next") is True and isinstance(cursor, str) and bool(cursor)


def _params(row):
    params = row.get("params") if isinstance(row, dict) else None
    return params if isinstance(params, dict) else {}
