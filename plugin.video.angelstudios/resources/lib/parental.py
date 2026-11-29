"""Parental-control choices for one Angel account.

Skip and Allow are the only choices this addon saves. Mixed is a display
label when a parent's children disagree. Angel cascades a parent choice to
its children. Mute, blur, and scene cuts stay inside Angel's player.
"""

LANGUAGE = "en"

LOADING = "Loading parental controls…"
EMPTY = "There are no categories to configure yet."
LOAD_FAILED = "We couldn't load your parental controls."
LOAD_FAILED_DETAIL = "Your saved settings are unchanged. Check your connection and retry."
TRY_AGAIN = "Try Again"
SAVE = "Save"
SAVE_AND_WATCH = "Save & Watch"
DISCARD = "Discard"
ALL_IN_GROUP = "All in this group"
OPEN_GROUP = "Enter opens this group."
SWITCH_ROW = "Enter switches Skip and Allow."
UNSAVED_HEADING = "Parental Controls"
UNSAVED = "Your changes are not saved. Discard them?"
KEEP_EDITING = "Keep editing"
CLOSE = "Close"
SKIP = "Skip"
ALLOW = "Allow"
MIXED = "Mixed"
ACCOUNT_DEFAULTS = "Changes will be saved to your account defaults."
SIGN_IN_AGAIN = "Sign in again to save your parental controls."
CANNOT_PLAY = "This video cannot be played yet."
DRM_NOT_INSTALLED = (
    "This video is protected by DRM. Widevine was not installed. "
    "Install it from the addon settings, under Install Widevine."
)

PROP_OFFER = "angel.parental"
PROP_STATE = "angel.parental.state"
PROP_ROWS = "angel.parental.rows"
PROP_MESSAGE = "angel.parental.message"
PROP_CLOSE = "angel.parental.close"

_CHOICE_WORD = {"skip": SKIP, "allow": ALLOW, "mixed": MIXED}


def count_value(value):
    """Return a category count. A boolean is not a count."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    if isinstance(value, float):
        if value != value:
            return 0
        value = int(value)
    if value < 0:
        return 0
    return value


def includes_english(availability):
    """True when this title offers English parental controls."""
    if not isinstance(availability, (list, tuple)):
        return False
    return any(item == LANGUAGE for item in availability)


def is_signed_out_error(errors):
    """True when Angel rejected the call because the viewer is signed out."""
    if not isinstance(errors, list):
        return False
    for error in errors:
        if not isinstance(error, dict):
            continue
        message = error.get("message")
        if isinstance(message, str) and "Not Authorized" in message:
            return True
        extensions = error.get("extensions")
        if isinstance(extensions, dict) and extensions.get("code") == "UNAUTHENTICATED":
            return True
    return False


def is_preference_warning(message):
    """True for the preference errors Angel expects us to log as warnings."""
    if not isinstance(message, str):
        return False
    text = message.lower()
    return "language not supported" in text or "not_found" in text


def catalog_session_input(content_id):
    """Arguments for a movie, episode, or special streaming session.

    The picture stays H.264. The viewer's video-quality setting picks the
    variant later. Catalog audio is CHANNELS_2 and catalog DRM is
    WIDEVINE_L3. A torch uses CHANNEL_2 and is a different input.
    """
    return {
        "input": {
            "contentId": content_id,
            "streamingArgs": {
                "segmentFormat": "M4S",
                "maxH264Level": "LEVEL_4_1",
                "maxHevcLevel": "LEVEL_0",
                "maxAudioChannels": "CHANNELS_2",
                "drmType": "WIDEVINE_L3",
            },
            "supportsStitching": True,
        }
    }


def manifest_type_for_url(url):
    """HLS or DASH from the path. The address itself is not logged."""
    if not isinstance(url, str) or not url:
        return "mpd"
    path = url.split("?", 1)[0].split("#", 1)[0].lower()
    if path.endswith(".m3u8"):
        return "hls"
    return "mpd"


def session_from_result(result):
    """Return the playable session fields, or None when Angel did not.

    The returned address is for the player. Callers must not log it.
    """
    if not isinstance(result, dict) or result.get("network") or result.get("errors"):
        return None
    data = result.get("data")
    session = data.get("createStreamingSession") if isinstance(data, dict) else None
    if not isinstance(session, dict):
        return None
    url = session.get("url")
    if not isinstance(url, str) or not url:
        return None
    license_url = session.get("drmLicenseUrl")
    certificate_url = session.get("drmCertificateUrl")
    return {
        "url": url,
        "drm_required": session.get("drmRequired") is True,
        "license_url": license_url if isinstance(license_url, str) else "",
        "certificate_url": certificate_url if isinstance(certificate_url, str) else "",
    }


def heading(project_name, title_name):
    """Player heading. The project name wins over the playing title."""
    name = project_name if isinstance(project_name, str) and project_name else ""
    if not name and isinstance(title_name, str):
        name = title_name
    if name:
        return f"Parental Controls For: {name}"
    return "Parental Controls For:"


def applied_counts(preferences):
    """Sum skipped and total counts for top-level categories only.

    A top-level category has no parentId. Child rows are already inside
    those totals. Both sums have to be above zero before the player shows
    "N of M applied."
    """
    skipped = 0
    total = 0
    for item in preferences or []:
        if not isinstance(item, dict) or item.get("parentId") not in (None, ""):
            continue
        skipped += count_value(item.get("skippedCount"))
        total += count_value(item.get("totalCount"))
    return skipped, total


def player_control_label(preferences):
    """Context-menu label. The count is present only when both sums are above zero."""
    skipped, total = applied_counts(preferences)
    if skipped > 0 and total > 0:
        return f"Parental Controls ({skipped} of {total} applied.)"
    return "Parental Controls"


def row_choice(node):
    """Skip, allow, or mixed for one category.

    A leaf uses the skipped flag. A parent uses its child counts. Mixed is
    not a choice the viewer can save. A parent whose children were not loaded
    still uses the counts when totalCount is set.
    """
    if not isinstance(node, dict):
        return "allow"
    if node.get("children"):
        return _parent_choice(node)
    # A category with no loaded children can still be a parent. totalCount is
    # that child total. A leaf leaves it at zero and uses skipped.
    if count_value(node.get("totalCount")) > 0:
        return _parent_choice(node)
    if node.get("skipped") is True:
        return "skip"
    return "allow"


def _parent_choice(node):
    total = count_value(node.get("totalCount"))
    skipped = count_value(node.get("skippedCount"))
    if total > 0 and skipped == total:
        return "skip"
    if skipped == 0:
        return "allow"
    return "mixed"


def row_title(node, depth=0):
    """Indented category name, with its occurrence count when Angel sent one."""
    if not isinstance(node, dict):
        return ""
    title = node.get("displayTitle")
    if not isinstance(title, str):
        title = ""
    occurrences = count_value(node.get("occurrenceTotalCount"))
    indent = "  " * max(depth, 0)
    if occurrences > 0:
        return f"{indent}{title} ({occurrences})".rstrip()
    return f"{indent}{title}".rstrip()


def row_text(node, depth=0):
    """Indented title, occurrence count, and the current choice."""
    if not isinstance(node, dict):
        return ALLOW
    word = _CHOICE_WORD[row_choice(node)]
    return f"{row_title(node, depth)}  {word}".rstrip()


def toggled_skipped(choice):
    """Enter on Skip sets Allow. Enter on Allow or Mixed sets Skip."""
    return choice != "skip"


def category_key(value):
    """Id used in the list. Angel sends integers. A boolean is not an id."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str) and value:
        return value
    return None


def category_update_id(value):
    """Id sent when saving. Angel's update takes a numeric id as an integer."""
    key = category_key(value)
    if key is None:
        return None
    if key.isdigit():
        return int(key)
    return key


def _cycles(node, by_id):
    seen = set()
    current_id = node.get("id")
    while isinstance(current_id, str) and current_id in by_id:
        if current_id in seen:
            return True
        seen.add(current_id)
        parent_id = by_id[current_id].get("parentId")
        if not isinstance(parent_id, str) or parent_id == current_id:
            return parent_id == current_id
        current_id = parent_id
    return False


def build_tree(preferences):
    """Top-level categories with their children attached.

    The first copy of an id wins. A missing parent, a self-parent, and a
    cycle are shown at the top so the row is not dropped.
    """
    by_id = {}
    ordered = []
    for item in preferences or []:
        if not isinstance(item, dict):
            continue
        category_id = category_key(item.get("id"))
        if category_id is None or category_id in by_id:
            continue
        node = dict(item)
        node["id"] = category_id
        node["parentId"] = category_key(item.get("parentId"))
        node["children"] = []
        by_id[category_id] = node
        ordered.append(node)

    roots = []
    for node in ordered:
        parent_id = node.get("parentId")
        parent = by_id.get(parent_id) if isinstance(parent_id, str) else None
        if parent is None or parent is node or _cycles(node, by_id):
            roots.append(node)
        else:
            parent["children"].append(node)
    return roots


def _page_row(node, depth, opens):
    """One row on the current page. A group opens. A single row toggles."""
    choice = row_choice(node)
    word = _CHOICE_WORD[choice]
    title = row_title(node, depth)
    return {
        "id": node.get("id"),
        "text": f"{title}  {word}".rstrip(),
        "title": title,
        "value": word,
        "choice": choice,
        "depth": depth,
        "has_children": bool(node.get("children")),
        "opens": opens,
        "toggle_id": None if opens else node.get("id"),
    }


def _all_row(node):
    """The first row inside a group. Enter sets that group and its children."""
    choice = row_choice(node)
    word = _CHOICE_WORD[choice]
    return {
        "id": f"all:{node.get('id')}",
        "text": f"{ALL_IN_GROUP}  {word}",
        "title": ALL_IN_GROUP,
        "value": word,
        "choice": choice,
        "depth": 0,
        "has_children": False,
        "opens": False,
        "toggle_id": node.get("id"),
    }


def visible_rows(tree, expanded):
    """Rows the list shows. A name with children is expanded only when asked."""
    rows = []
    opened = expanded or set()

    def walk(nodes, depth):
        for node in nodes:
            children = node.get("children") or []
            choice = row_choice(node)
            rows.append(
                {
                    "id": node.get("id"),
                    "text": row_text(node, depth),
                    "title": row_title(node, depth),
                    "value": f"[{_CHOICE_WORD[choice]}]",
                    "choice": choice,
                    "depth": depth,
                    "has_children": bool(children),
                }
            )
            if children and node.get("id") in opened:
                walk(children, depth + 1)

    walk(tree or [], 0)
    return rows


def find_node(nodes, category_id):
    """Return the category, searching children as well."""
    for node in nodes or []:
        if node.get("id") == category_id:
            return node
        found = find_node(node.get("children") or [], category_id)
        if found is not None:
            return found
    return None


def _refresh_parent_counts(node):
    children = node.get("children") or []
    for child in children:
        _refresh_parent_counts(child)
    if not children:
        return
    total = count_value(node.get("totalCount"))
    if total <= 0:
        total = len(children)
        node["totalCount"] = total
    if all(row_choice(child) == "skip" for child in children):
        node["skippedCount"] = total
        node["skipped"] = True
    elif all(row_choice(child) == "allow" for child in children):
        node["skippedCount"] = 0
        node["skipped"] = False
    else:
        partial = sum(1 for child in children if row_choice(child) != "allow")
        node["skippedCount"] = partial if partial < total else total - 1


def cascade_skipped(nodes, category_id, skipped):
    """Copy one saved choice onto that category and its descendants."""
    node = find_node(nodes, category_id)
    if node is None:
        return False
    _set_skipped(node, skipped is True)
    for root in nodes or []:
        _refresh_parent_counts(root)
    return True


def _set_skipped(node, skipped):
    node["skipped"] = skipped
    # A row with no children still shows Skip or Allow from Angel's counts.
    # The counts have to move with the choice, or Enter leaves the word unchanged.
    children = node.get("children") or []
    total = count_value(node.get("totalCount"))
    if not children and total > 0:
        node["skippedCount"] = total if skipped else 0
    for child in children:
        _set_skipped(child, skipped)


def flatten_tree(nodes):
    """Preference list again, without the children field."""
    items = []

    def walk(node):
        items.append({key: value for key, value in node.items() if key != "children"})
        for child in node.get("children") or []:
            walk(child)

    for node in nodes or []:
        walk(node)
    return items


def merge_payload(preferences, payload, category_id, skipped):
    """Apply Angel's save result, then cascade when children were not returned."""
    updates = {}
    for item in payload or []:
        if isinstance(item, dict) and isinstance(item.get("id"), str):
            updates[item["id"]] = item
    merged = []
    for item in preferences or []:
        if not isinstance(item, dict):
            continue
        copy = dict(item)
        update = updates.get(copy.get("id"))
        if isinstance(update, dict):
            for key in ("key", "displayTitle", "parentId", "skipped", "skippedCount", "totalCount"):
                if key in update:
                    copy[key] = update[key]
        merged.append(copy)
    tree = build_tree(merged)
    cascade_skipped(tree, category_id, skipped)
    return flatten_tree(tree)


def load_view(result):
    """What the dialog shows after a preference read."""
    failed = {
        "state": "error",
        "preferences": [],
        "message": LOAD_FAILED,
        "detail": LOAD_FAILED_DETAIL,
    }
    if not isinstance(result, dict) or result.get("network") or result.get("errors"):
        return failed
    data = result.get("data")
    user = data.get("user") if isinstance(data, dict) else None
    if not isinstance(user, dict) or "parentalControlPreferences" not in user:
        return failed
    preferences = user.get("parentalControlPreferences")
    if not isinstance(preferences, list):
        return failed
    if not preferences:
        return {"state": "empty", "preferences": [], "message": EMPTY, "detail": ""}
    return {"state": "ready", "preferences": preferences, "message": "", "detail": ""}


def _choice_map(nodes):
    found = {}

    def walk(items):
        for node in items or []:
            if not isinstance(node, dict):
                continue
            category_id = node.get("id")
            if isinstance(category_id, str):
                found[category_id] = row_choice(node)
            walk(node.get("children"))

    walk(nodes)
    return found


def save_outcome(result):
    """saved, signed_out, or revert. A network failure reverts with no notice."""
    if not isinstance(result, dict) or result.get("network"):
        return "revert"
    errors = result.get("errors") or []
    if errors:
        if is_signed_out_error(errors):
            return "signed_out"
        return "revert"
    data = result.get("data")
    payload = data.get("updateParentalControlPreferences") if isinstance(data, dict) else None
    if not isinstance(payload, list):
        return "revert"
    return "saved"


class Panel:
    """Category list for one dialog. Enter edits a row. Save writes the edits."""

    def __init__(self, player=False, project_name="", title_name=""):
        self.player = bool(player)
        self.project_name = project_name if isinstance(project_name, str) else ""
        self.title_name = title_name if isinstance(title_name, str) else ""
        self.focus_id = None
        self.changed = False
        self.preferences = []
        self.tree = []
        self.state = "loading"
        self.message = LOADING
        self.detail = ""
        self.stack = []
        self._explicit = {}
        self._snapshot = {}
        self.restart = False

    def heading_text(self):
        """Settings has no episode name. An episode dialog and the player do."""
        if self.player or self.project_name or self.title_name:
            return heading(self.project_name, self.title_name)
        return ""

    def show_load(self, result):
        view = load_view(result)
        self.state = view["state"]
        self.message = view["message"]
        self.detail = view["detail"]
        self.preferences = view["preferences"]
        self.tree = build_tree(self.preferences)
        self.stack = []
        self._store_snapshot()
        self._keep_focus()
        return view

    def visible(self):
        """The open page. The first page is the groups. An open group lists its children."""
        node = self._page_node()
        if node is None:
            return [_page_row(item, 0, bool(item.get("children"))) for item in self.tree if isinstance(item, dict)]
        rows = [_all_row(node)]
        for child in node.get("children") or []:
            if isinstance(child, dict):
                rows.append(_page_row(child, 1, bool(child.get("children"))))
        return rows

    def activate_focused(self):
        """Enter opens a group. Enter on a single row, or on All, switches Skip and Allow."""
        row = self._focused_visible()
        if row is None:
            return False
        if row.get("opens"):
            self.stack.append(row["id"])
            self.focus_id = f"all:{row['id']}"
            return True
        toggle_id = row.get("toggle_id")
        if not toggle_id:
            return False
        current = self.focus_id
        self.focus_id = toggle_id
        changed = self.toggle_choice()
        self.focus_id = current
        return changed

    def back_page(self):
        """Leave the open group. False on the first page, where Back closes the screen."""
        if not self.stack:
            return False
        self.focus_id = self.stack.pop()
        return True

    def hint(self):
        row = self._focused_visible()
        if row is not None and row.get("opens"):
            return OPEN_GROUP
        return SWITCH_ROW

    def _page_node(self):
        while self.stack:
            node = find_node(self.tree, self.stack[-1])
            if node is not None:
                return node
            self.stack.pop()
        return None

    def _focused_visible(self):
        for row in self.visible():
            if row.get("id") == self.focus_id:
                return row
        return None

    def toggle_choice(self):
        """Enter flips the focused row. A parent flip replaces edits on its children."""
        node = find_node(self.tree, self.focus_id)
        if node is None:
            return False
        skipped = toggled_skipped(row_choice(node))
        if not cascade_skipped(self.tree, self.focus_id, skipped):
            return False
        self._clear_descendant_edits(self.focus_id)
        self._explicit.pop(self.focus_id, None)
        self._explicit[self.focus_id] = skipped is True
        self._prune_explicit()
        return True

    def pending_updates(self):
        """Edits to save. A parent goes before a child so Angel's cascade does not wipe the child."""
        ranked = []
        for index, (category_id, skipped) in enumerate(self._explicit.items()):
            ranked.append((self._depth(category_id), index, category_id, bool(skipped)))
        ranked.sort()
        return [(category_id, skipped) for _, _, category_id, skipped in ranked]

    def mark_saved(self, category_id):
        """One update reached Angel. A later failure can retry what is left.

        The snapshot follows that save, including Angel's cascade. An edit that
        has not been sent stays pending, so changing the saved row back is not
        dropped on the next Save.
        """
        skipped = self._explicit.pop(category_id, None)
        self.changed = True
        if skipped is None:
            return
        self._note_saved_choice(category_id, skipped is True)

    def finish_save(self, refetch):
        """Every pending edit was saved. Reload when Angel answers."""
        self.changed = True
        self.restart = True
        fresh = None
        if callable(refetch):
            try:
                fresh = refetch()
            except Exception:
                fresh = None
        view = load_view(fresh) if isinstance(fresh, dict) else {"state": "error"}
        if view["state"] in ("ready", "empty"):
            self.state = view["state"]
            self.message = view["message"]
            self.detail = view["detail"]
            self.preferences = view["preferences"]
            self.tree = build_tree(self.preferences)
        else:
            self.preferences = flatten_tree(self.tree)
        self._store_snapshot()
        self._keep_focus()

    def control_label(self):
        return player_control_label(self.preferences)

    def apply_save(self, result, category_id, skipped, refetch):
        """Keep the row when the save fails. A signed-out save asks the viewer to sign in."""
        outcome = save_outcome(result)
        if outcome != "saved":
            return outcome
        self.changed = True
        fresh = None
        if callable(refetch):
            try:
                fresh = refetch()
            except Exception:
                fresh = None
        view = load_view(fresh) if fresh is not None else {"state": "error"}
        if view["state"] in ("ready", "empty"):
            self.state = view["state"]
            self.message = view["message"]
            self.detail = view["detail"]
            self.preferences = view["preferences"]
            self.tree = build_tree(self.preferences)
            self._store_snapshot()
            self._keep_focus()
            return "saved"
        data = result.get("data") if isinstance(result, dict) else None
        payload = data.get("updateParentalControlPreferences") if isinstance(data, dict) else None
        self.preferences = merge_payload(self.preferences, payload, category_id, skipped)
        self.tree = build_tree(self.preferences)
        self.state = "ready" if self.tree else "empty"
        self.message = "" if self.tree else EMPTY
        self.detail = ""
        self._store_snapshot()
        self._keep_focus()
        return "saved"

    def _store_snapshot(self):
        self._explicit = {}
        self._snapshot = _choice_map(self.tree)

    def _clear_descendant_edits(self, category_id):
        node = find_node(self.tree, category_id)

        def walk(children):
            for child in children or []:
                if not isinstance(child, dict):
                    continue
                self._explicit.pop(child.get("id"), None)
                walk(child.get("children"))

        if node is not None:
            walk(node.get("children"))

    def _note_saved_choice(self, category_id, skipped):
        """Record the choice Angel stored, and the same choice on each child."""
        word = "skip" if skipped else "allow"
        node = find_node(self.tree, category_id)

        def walk(current):
            if not isinstance(current, dict):
                return
            current_id = current.get("id")
            if isinstance(current_id, str):
                self._snapshot[current_id] = word
            for child in current.get("children") or []:
                walk(child)

        if node is None:
            self._snapshot[category_id] = word
            return
        walk(node)

    def _prune_explicit(self):
        choices = _choice_map(self.tree)
        for category_id in list(self._explicit):
            if self._saved_subtree_differs(category_id, choices):
                continue
            if choices.get(category_id) != self._snapshot.get(category_id):
                continue
            if self._ancestor_would_overwrite(category_id):
                continue
            self._explicit.pop(category_id, None)

    def _saved_subtree_differs(self, category_id, choices):
        """True when a child no longer matches the choice Angel last stored."""
        node = find_node(self.tree, category_id)
        if node is None:
            return False

        def walk(children):
            for child in children or []:
                if not isinstance(child, dict):
                    continue
                child_id = child.get("id")
                if isinstance(child_id, str) and choices.get(child_id) != self._snapshot.get(child_id):
                    return True
                if walk(child.get("children")):
                    return True
            return False

        return walk(node.get("children"))

    def _ancestor_would_overwrite(self, category_id):
        node = find_node(self.tree, category_id)
        seen = set()
        while isinstance(node, dict):
            parent_id = node.get("parentId")
            if not isinstance(parent_id, str) or parent_id in seen:
                return False
            seen.add(parent_id)
            if parent_id in self._explicit:
                parent_skipped = self._explicit[parent_id] is True
                current = find_node(self.tree, category_id)
                current_skipped = isinstance(current, dict) and current.get("skipped") is True
                if current_skipped != parent_skipped:
                    return True
            node = find_node(self.tree, parent_id)
        return False

    def _depth(self, category_id):
        depth = 0
        node = find_node(self.tree, category_id)
        seen = set()
        while isinstance(node, dict):
            parent_id = node.get("parentId")
            if not isinstance(parent_id, str) or parent_id in seen:
                break
            seen.add(parent_id)
            parent = find_node(self.tree, parent_id)
            if parent is None:
                break
            depth += 1
            node = parent
        return depth

    def _keep_focus(self):
        rows = self.visible()
        ids = [row["id"] for row in rows]
        if self.focus_id in ids:
            return
        self.focus_id = ids[0] if ids else None
