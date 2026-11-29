"""Turn Angel Discover payloads into menu rows.

This module does not call the network and does not import Kodi. The interface
loads the pages. The menu draws the rows this module returns.
"""

from typing import Any, Callable, Optional

DISCOVER_PAGE_SIZE = 20
RAIL_PAGE_SIZE = 10
# A list that never finishes fails the load. The rows already read are not shown.
MAX_CONFIG_PAGES = 50

EMPTY_MESSAGE = "Nothing to show right now."
FAILED_MESSAGE = "Failed to load Discover."
UNAVAILABLE_MESSAGE = "This list is not available yet."
LOAD_MORE_LABEL = "[Load More...]"

SETTING_ID = "show_discover"
CONFIG_ID_SETTING = "discover_config_id"
CONFIG_VIEWER_SETTING = "discover_config_viewer"

_CATALOG_TYPES = {
    "ContentMovie": "movies",
    "ContentSeries": "series",
    "ContentSpecial": "specials",
}
_PROJECT_TYPES = {
    "movie": "movies",
    "series": "series",
    "special": "specials",
}
_ROW_KINDS = {
    "DiscoverRail": "rail",
    "DiscoverFeaturedTitle": "featured",
    "RecommendationTitleRail": "recommendations",
    "RecommendationBannerRail": "banners",
    "ContinueWatchingRail": "continue",
    "UserDefaultWatchListRail": "watchlist",
    "ComingSoonRail": "unavailable",
    "TheatricalRail": "unavailable",
    "GuildTorchVotingRail": "unavailable",
}


def _text(value: Any) -> str:
    if isinstance(value, str):
        stripped = value.strip()
        if stripped:
            return stripped
    return ""


def _project_type(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return _PROJECT_TYPES.get(value.strip().lower(), "")


def _project_slug(content: dict[str, Any]) -> str:
    project = content.get("project")
    if isinstance(project, dict):
        slug = _text(project.get("slug"))
        if slug:
            return slug
    return _text(content.get("projectSlug"))


def _page_info(page_info: Any) -> tuple[bool, Optional[str]]:
    if not isinstance(page_info, dict):
        return False, None
    cursor = page_info.get("endCursor")
    if page_info.get("hasNextPage") is True and isinstance(cursor, str) and cursor:
        return True, cursor
    return False, None


def title_target(content: Any) -> Optional[dict[str, Any]]:
    """One movie, series, special, episode, or season. None omits the title."""
    if not isinstance(content, dict):
        return None
    typename = content.get("__typename")
    if not isinstance(typename, str):
        return None
    name = _text(content.get("name"))
    slug = _project_slug(content)
    if typename in _CATALOG_TYPES:
        if not name or not slug:
            return None
        return {
            "label": name,
            "action": "seasons_menu",
            "content_type": _CATALOG_TYPES[typename],
            "project_slug": slug,
            "is_folder": True,
        }
    project = content.get("project")
    project_dict = project if isinstance(project, dict) else {}
    content_type = _project_type(project_dict.get("projectType"))
    if typename == "ContentEpisode":
        guid = _text(content.get("id"))
        if not name or not slug or not guid:
            return None
        item = {
            "label": name,
            "action": "play_episode",
            "project_slug": slug,
            "episode_guid": guid,
            "is_folder": False,
        }
        if content_type:
            item["content_type"] = content_type
        return item
    if typename == "ContentSeason":
        season_id = _text(content.get("id"))
        if not slug or not season_id or not content_type:
            return None
        number = content.get("seasonNumber")
        label = name
        if not label and isinstance(number, int) and not isinstance(number, bool):
            label = f"Season {number}"
        if not label:
            label = _text(project_dict.get("name"))
        if not label:
            return None
        return {
            "label": label,
            "action": "episodes_menu",
            "content_type": content_type,
            "project_slug": slug,
            "season_id": season_id,
            "is_folder": True,
        }
    return None


def banner_target(project: Any) -> Optional[dict[str, Any]]:
    """A banner opens the same catalog screen as Movies, Series, or Dry Bar."""
    if not isinstance(project, dict):
        return None
    slug = _text(project.get("slug"))
    name = _text(project.get("name"))
    if not slug or not name:
        return None
    content_type = _project_type(project.get("projectType"))
    title = project.get("title")
    if not content_type and isinstance(title, dict):
        mapped = _CATALOG_TYPES.get(title.get("__typename"))
        content_type = mapped if isinstance(mapped, str) else ""
    if not content_type:
        return None
    return {
        "label": name,
        "action": "seasons_menu",
        "content_type": content_type,
        "project_slug": slug,
        "is_folder": True,
    }


def _config_row(node: Any) -> Optional[dict[str, Any]]:
    if not isinstance(node, dict):
        return None
    typename = node.get("__typename")
    if not isinstance(typename, str):
        return None
    kind = _ROW_KINDS.get(typename)
    if kind is None:
        return None
    if kind == "featured":
        target = title_target(node.get("content"))
        if target is None:
            return None
        return {"kind": "featured", "title": target["label"], "target": target}
    title = _text(node.get("title"))
    if not title:
        return None
    if kind in ("continue", "watchlist", "unavailable"):
        return {"kind": kind, "title": title}
    rail_id = _text(node.get("id"))
    if not rail_id:
        return None
    row: dict[str, Any] = {"kind": kind, "title": title, "id": rail_id}
    if kind == "rail":
        rail_type = node.get("type")
        row["rail_type"] = rail_type if isinstance(rail_type, str) else ""
    return row


def parse_config_page(config: Any) -> Optional[dict[str, Any]]:
    """Rows from one getDiscoverConfig page. None means the page is unusable."""
    if not isinstance(config, dict):
        return None
    connection = config.get("itemsConnection")
    if not isinstance(connection, dict):
        return None
    edges = connection.get("edges")
    if not isinstance(edges, list):
        return None
    rows = []
    for edge in edges:
        node = edge.get("node") if isinstance(edge, dict) else None
        row = _config_row(node)
        if row is not None:
            rows.append(row)
    has_next, cursor = _page_info(connection.get("pageInfo"))
    return {"rows": rows, "has_next": has_next, "end_cursor": cursor}


def _connection_items(
    connection: Any,
    content_of: Callable[[Any], Any],
    start: int,
    number_edges: bool,
) -> Optional[dict[str, Any]]:
    if not isinstance(connection, dict):
        return None
    edges = connection.get("edges")
    if not isinstance(edges, list):
        return None
    if not isinstance(start, int) or isinstance(start, bool) or start < 1:
        start = 1
    items = []
    for index, edge in enumerate(edges):
        node = edge.get("node") if isinstance(edge, dict) else None
        content = content_of(node)
        target = title_target(content)
        if target is None:
            continue
        if number_edges:
            target = dict(target)
            target["label"] = f"{start + index} {target['label']}"
        items.append(target)
    has_next, cursor = _page_info(connection.get("pageInfo"))
    return {
        "items": items,
        "has_next": has_next,
        "end_cursor": cursor,
        "next_start": start + len(edges),
    }


def _node_content(node: Any) -> Any:
    if not isinstance(node, dict):
        return None
    return node.get("content")


def _node_title(node: Any) -> Any:
    if not isinstance(node, dict):
        return None
    return node.get("title")


def parse_rail_page(rail: Any, start: int = 1) -> Optional[dict[str, Any]]:
    """Titles on one Discover rail. TOP_10 labels use the edge index."""
    if not isinstance(rail, dict):
        return None
    numbered = rail.get("type") == "TOP_10"
    return _connection_items(rail.get("itemsConnection"), _node_content, start, numbered)


def parse_recommendation_page(rail: Any, start: int = 1) -> Optional[dict[str, Any]]:
    """Titles on one recommendation rail, including Top Picks For You."""
    if not isinstance(rail, dict):
        return None
    return _connection_items(rail.get("itemsConnection"), _node_title, start, False)


def parse_banner_page(rail: Any) -> Optional[dict[str, Any]]:
    """Banner projects. A banner with no project name or slug is omitted."""
    if not isinstance(rail, dict):
        return None
    connection = rail.get("itemsConnection")
    if not isinstance(connection, dict):
        return None
    edges = connection.get("edges")
    if not isinstance(edges, list):
        return None
    items = []
    for edge in edges:
        node = edge.get("node") if isinstance(edge, dict) else None
        banner = node.get("banner") if isinstance(node, dict) else None
        project = banner.get("project") if isinstance(banner, dict) else None
        target = banner_target(project)
        if target is not None:
            items.append(target)
    has_next, cursor = _page_info(connection.get("pageInfo"))
    return {
        "items": items,
        "has_next": has_next,
        "end_cursor": cursor,
        "next_start": 1 + len(edges),
    }
