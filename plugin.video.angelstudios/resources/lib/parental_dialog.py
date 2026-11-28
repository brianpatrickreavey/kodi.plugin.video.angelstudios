"""Kodi dialog for Skip and Allow.

The first page lists each group. Enter opens a group.
Inside a group, Enter switches Skip and Allow. All sets the whole group.
Save writes the edits. Discard throws them away and closes.
Back leaves a group. On the first page, Back asks when edits are still unsaved.
The player labels Save as Save & Watch. Playback resumes only after a save.
"""

import threading

import xbmc  # type: ignore
import xbmcgui  # type: ignore

from parental import (
    ACCOUNT_DEFAULTS,
    DISCARD,
    KEEP_EDITING,
    LOADING,
    PROP_CLOSE,
    PROP_MESSAGE,
    PROP_ROWS,
    PROP_STATE,
    SAVE,
    SAVE_AND_WATCH,
    TRY_AGAIN,
    UNSAVED,
    UNSAVED_HEADING,
    Panel,
    save_outcome,
)

_BACK_ACTIONS = (10, 92, 110)
_SELECT = 7
_PAUSE = 12
_MOUSE_LEFT = 100
_LIST = 200
_HINT = 104
_RETRY = 302
_SAVE = 400
_DISMISS = 401


def _trace(message):
    """Write one line to the Kodi log. Used while Enter is still not changing a row."""
    log = getattr(xbmc, "log", None)
    if not callable(log):
        return
    try:
        log(f"Angel Studios: Parental: {message}", getattr(xbmc, "LOGINFO", 1))
    except Exception:
        return


def _whole_number(value):
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _dialog_base():
    """WindowXMLDialog when Kodi provides it. Tests get a plain stand-in."""
    base = getattr(xbmcgui, "WindowXMLDialog", None)
    if isinstance(base, type):
        return base

    class _Base:
        def __init__(self):
            self._properties = {}

        def setProperty(self, key, value):
            self._properties[key] = value

        def getProperty(self, key):
            return self._properties.get(key, "")

        def close(self):
            return None

        def doModal(self):
            self.onInit()

    return _Base


class ParentalDialog(_dialog_base()):
    """Groups, then the rows inside one group. Save writes the edits."""

    def __init__(self, *args, **kwargs):
        base = getattr(xbmcgui, "WindowXMLDialog", None)
        if isinstance(base, type):
            super().__init__(*args)
        else:
            super().__init__()
        self.panel = kwargs.get("panel")
        self.loader = kwargs.get("loader")
        self.saver = kwargs.get("saver")
        self.refetch = kwargs.get("refetch")
        self.notify = kwargs.get("notify")
        self._closed = False
        # Enter calls onClick and then onAction. The second call must not switch the row back.
        self._armed = False
        self._watcher = None

    def onInit(self):  # noqa: N802 - Kodi callback name
        if self.panel is None:
            self.panel = Panel()
        self._set_label(100, self.panel.heading_text())
        self._set_label(101, ACCOUNT_DEFAULTS if self.panel.player else "")
        self._set_label(_RETRY, TRY_AGAIN)
        save_label = SAVE_AND_WATCH if self.panel.player else SAVE
        self._set_label(_SAVE, save_label)
        self._set_label(_DISMISS, DISCARD)
        self.setProperty("player", "1" if self.panel.player else "")
        self._load()
        self._focus_for_state()
        self._trace_screen("opened")
        self._watch_close()

    def onClick(self, control_id):  # noqa: N802 - Kodi callback name
        _trace(f"click control={control_id} {self._screen_text()}")
        if control_id == _LIST:
            self._activate_from_list()
            return
        if control_id == _RETRY:
            self._load()
            self._focus_for_state()
            return
        if control_id == _SAVE:
            self._commit()
            return
        if control_id == _DISMISS:
            self.close()

    def onAction(self, action):  # noqa: N802 - Kodi callback name
        action_id = _whole_number(action.getId()) if hasattr(action, "getId") else None
        button = _whole_number(action.getButtonCode()) if hasattr(action, "getButtonCode") else None
        _trace(f"key action={action_id} button={button} {self._screen_text()}")
        if action_id in _BACK_ACTIONS:
            self._armed = False
            _trace("back")
            self._close_from_back()
            return
        if action_id == _PAUSE and self._row_keys_apply():
            self._armed = False
            _trace("space changing the highlighted row")
            self._focus_list()
            self._sync_focus()
            self._activate_row()
            return
        if action_id == _SELECT and self._row_keys_apply():
            # onClick already switched the row when the list has focus.
            # Enter still arrives here when the list could not take focus.
            if self._armed:
                self._armed = False
                _trace("select skipped, row already changed")
                return
            _trace("select changing the highlighted row")
            self._focus_list()
            self._sync_focus()
            self._activate_row()
            return
        if action_id in (_SELECT, _PAUSE):
            _trace(f"select skipped focus={self._current_focus()}")
        self._armed = False
        if action_id != _MOUSE_LEFT:
            self._sync_focus()
        self._show_hint()

    def _activate_from_list(self):
        """Switch once. A second click from the same Enter is ignored until onAction finishes it."""
        if self._armed:
            _trace("click skipped, row already changed")
            return
        self._armed = True
        self._sync_focus()
        self._activate_row()

    def _activate_row(self):
        changed = bool(self.panel.activate_focused()) if self.panel is not None else False
        _trace(f"row changed={changed} highlighted={self._highlighted_text()!r} page={self._page_texts()}")
        if changed:
            self._fill_list()
        else:
            self._show_hint()

    def _screen_text(self):
        panel = self.panel
        state = panel.state if panel is not None else None
        return (
            f"focus={self._current_focus()} selected={self._selected_position()} "
            f"state={state} highlighted={self._highlighted_text()!r} armed={self._armed}"
        )

    def _trace_screen(self, reason):
        _trace(f"{reason} {self._screen_text()} page={self._page_texts()}")

    def _highlighted_text(self):
        panel = self.panel
        if panel is None:
            return ""
        for row in panel.visible():
            if row.get("id") == panel.focus_id:
                return row.get("text") or ""
        return ""

    def _page_texts(self):
        panel = self.panel
        if panel is None or panel.state != "ready":
            return []
        return [row.get("text") or "" for row in panel.visible()]

    def _selected_position(self):
        control = self._control(_LIST)
        if control is None or not hasattr(control, "getSelectedPosition"):
            return None
        try:
            return _whole_number(control.getSelectedPosition())
        except Exception:
            return None

    def _current_focus(self):
        getter = getattr(self, "getFocusId", None)
        if not callable(getter):
            return _LIST
        try:
            return getter()
        except Exception:
            return None

    def _row_keys_apply(self):
        """Enter and Space change a row unless Save, Discard, or Try Again has the key."""
        if self._current_focus() in (_SAVE, _DISMISS, _RETRY):
            return False
        panel = self.panel
        return panel is not None and panel.state == "ready" and bool(panel.visible())

    def _focus_list(self):
        setter = getattr(self, "setFocusId", None)
        if not callable(setter):
            return
        try:
            setter(_LIST)
        except Exception:
            return

    def _list_has_focus(self):
        return self._current_focus() == _LIST

    def _close_from_back(self):
        """Back leaves a group. On the first page it closes, and asks when edits are unsaved."""
        if self.panel is not None and self.panel.back_page():
            self._fill_list()
            self._focus_for_state()
            return
        pending = self.panel.pending_updates() if self.panel is not None else []
        if pending and not self._discard_confirmed():
            return
        self.close()

    def _discard_confirmed(self):
        """True when the viewer chooses Discard. Keep editing, Back, and a failed prompt stay open."""
        dialog_type = getattr(xbmcgui, "Dialog", None)
        if not callable(dialog_type):
            return False
        try:
            answer = dialog_type().yesno(UNSAVED_HEADING, UNSAVED, KEEP_EDITING, DISCARD)
        except Exception:
            return False
        return answer is True

    def close(self):
        if self._closed is True:
            return
        self._closed = True
        self._clear_dialog_properties()
        closer = getattr(super(), "close", None)
        if callable(closer):
            closer()

    def _load(self):
        self.panel.state = "loading"
        self.panel.message = LOADING
        self.panel.detail = ""
        self._publish()
        try:
            result = self.loader() if callable(self.loader) else None
        except Exception:
            result = {"network": True}
        self.panel.show_load(result)
        self._fill_list()

    def _commit(self):
        """Write pending edits. The window stays open when one of them fails."""
        updates = self.panel.pending_updates()
        if not updates:
            self.close()
            return
        if not callable(self.saver):
            return
        for category_id, skipped in updates:
            try:
                result = self.saver(category_id, skipped)
            except Exception:
                result = {"network": True}
            outcome = save_outcome(result)
            if outcome != "saved":
                if outcome == "signed_out" and callable(self.notify):
                    self.notify()
                self._fill_list()
                return
            self.panel.mark_saved(category_id)
        self.panel.finish_save(self.refetch)
        self._fill_list()
        self.close()

    def _fill_list(self):
        self._set_label(102, self.panel.message)
        self._set_label(103, self.panel.detail)
        self.setProperty("state", self.panel.state)
        control = self._control(_LIST)
        rows = self.panel.visible()
        painted = False
        rebuilt = False
        if control is not None and hasattr(control, "reset"):
            # Rebuilding a focused list makes the next Up or Down do nothing.
            painted = self._paint_rows(control, rows)
            if not painted:
                self._rebuild_rows(control, rows)
                rebuilt = True
        _trace(f"list painted={painted} count={self._list_size(control) if control else None}")
        self._show_hint()
        self._publish()
        # A new page clears the list, so the highlight falls off. The next arrow
        # would only put it back. Put it back now, before that arrow.
        if rebuilt and self.panel.state == "ready" and self.panel.visible():
            self._focus_for_state()

    def _paint_rows(self, control, rows):
        """Write the new Skip or Allow word onto the rows already on screen."""
        if self._list_size(control) != len(rows):
            return False
        getter = getattr(control, "getListItem", None)
        if not callable(getter):
            return False
        items = []
        for index, row in enumerate(rows):
            try:
                item = getter(index)
            except Exception:
                return False
            if item is None or not hasattr(item, "getProperty"):
                return False
            current = item.getProperty("category_id")
            if not isinstance(current, str) or current != (row.get("id") or ""):
                return False
            items.append(item)
        for item, row in zip(items, rows):
            self._write_row(item, row)
        return True

    def _rebuild_rows(self, control, rows):
        control.reset()
        selected = 0
        items = []
        for index, row in enumerate(rows):
            item = xbmcgui.ListItem(label=row.get("text") or row.get("title") or "")
            self._write_row(item, row)
            items.append(item)
            if row["id"] == self.panel.focus_id:
                selected = index
        adder = getattr(control, "addItems", None)
        if callable(adder):
            adder(items)
        else:
            for item in items:
                control.addItem(item)
        if rows and hasattr(control, "selectItem"):
            control.selectItem(selected)

    def _write_row(self, item, row):
        text = row.get("text") or row.get("title") or ""
        if hasattr(item, "setLabel"):
            item.setLabel(text)
        if hasattr(item, "setProperty"):
            item.setProperty("choice", row["choice"])
            item.setProperty("category_id", row["id"] or "")

    def _list_size(self, control):
        getter = getattr(control, "size", None)
        if not callable(getter):
            return None
        try:
            count = getter()
        except Exception:
            return None
        if isinstance(count, bool) or not isinstance(count, int):
            return None
        return count

    def _show_hint(self):
        hint = self.panel.hint() if self.panel is not None else ""
        self._set_label(_HINT, hint)

    def _focus_for_state(self):
        """Put the remote on the list once the rows exist.

        The window opens before the list is visible, so the skin default
        cannot land there. Arrow keys only move along the links in the XML.
        """
        setter = getattr(self, "setFocusId", None)
        if not callable(setter):
            return
        if self.panel.state == "ready" and self.panel.visible():
            # The list cannot take focus until Kodi has applied its rows.
            sleeper = getattr(xbmc, "sleep", None)
            if callable(sleeper):
                try:
                    sleeper(50)
                except Exception:
                    pass
            try:
                setter(_LIST)
            except Exception:
                _trace("focus on the list failed")
                return
            _trace("asked the list to take the highlight")
        elif self.panel.state == "error":
            setter(_RETRY)
        else:
            setter(_DISMISS)

    def _sync_focus(self):
        control = self._control(_LIST)
        if control is None or not hasattr(control, "getSelectedPosition"):
            return
        position = control.getSelectedPosition()
        rows = self.panel.visible()
        if isinstance(position, int) and 0 <= position < len(rows):
            self.panel.focus_id = rows[position]["id"]

    def _publish(self):
        home = _home()
        if home is None:
            return
        rows = self.panel.visible() if self.panel.state == "ready" else []
        message = self.panel.message
        if self.panel.detail:
            message = f"{message}\n{self.panel.detail}"
        home.setProperty(PROP_STATE, self.panel.state)
        home.setProperty(PROP_ROWS, "\n".join(row["text"] for row in rows))
        home.setProperty(PROP_MESSAGE, message)

    def _clear_dialog_properties(self):
        home = _home()
        if home is None:
            return
        for name in (PROP_STATE, PROP_ROWS, PROP_MESSAGE, PROP_CLOSE):
            clearer = getattr(home, "clearProperty", None)
            if callable(clearer):
                clearer(name)
            else:
                home.setProperty(name, "")

    def _watch_close(self):
        """Close when the integration check sets the close property.

        A modal dialog does not see that change through onAction. The watcher
        exits immediately when this is not a real Kodi monitor.
        """
        if self._watcher is not None:
            return
        self._watcher = threading.Thread(target=self._close_when_asked, name="parental-close", daemon=True)
        self._watcher.start()

    def _close_when_asked(self):
        monitor_type = getattr(xbmc, "Monitor", None)
        monitor = monitor_type() if callable(monitor_type) else None
        home = _home()
        while self._closed is not True:
            if home is not None:
                try:
                    if home.getProperty(PROP_CLOSE) == "1":
                        self.close()
                        return
                except Exception:
                    return
            if monitor is None or not hasattr(monitor, "waitForAbort"):
                return
            waited = monitor.waitForAbort(0.2)
            if waited is not False:
                return

    def _set_label(self, control_id, text):
        control = self._control(control_id)
        if control is not None and hasattr(control, "setLabel"):
            control.setLabel(text)

    def _control(self, control_id):
        getter = getattr(self, "getControl", None)
        if not callable(getter):
            return None
        try:
            return getter(control_id)
        except Exception:
            return None


def _home():
    window = getattr(xbmcgui, "Window", None)
    if not callable(window):
        return None
    try:
        return window(10000)
    except Exception:
        return None


def _addon_path(ui):
    addon = getattr(ui, "addon", None)
    getter = getattr(addon, "getAddonInfo", None) if addon else None
    if not callable(getter):
        return ""
    try:
        path = getter("path")
    except Exception:
        return ""
    return path if isinstance(path, str) else ""


def _callbacks(ui, content_id):
    interface = getattr(ui, "angel_interface", None)

    def loader():
        fetch = getattr(interface, "fetch_parental_preferences", None)
        if not callable(fetch):
            return {"network": True}
        return fetch(content_id)

    def saver(category_id, skipped):
        update = getattr(interface, "update_parental_preference", None)
        if not callable(update):
            return {"network": True}
        return update(category_id, skipped, content_id)

    def notify():
        from parental import SIGN_IN_AGAIN

        ui.show_notification(SIGN_IN_AGAIN)

    return loader, saver, loader, notify


def open_parental_dialog(ui, player=False, content_id=None, project_name="", title_name=""):
    """Open the dialog and return it after the viewer closes it."""
    panel = Panel(player=player, project_name=project_name, title_name=title_name)
    scoped = content_id if isinstance(content_id, str) and content_id else None
    loader, saver, refetch, notify = _callbacks(ui, scoped)
    dialog = ParentalDialog(
        "ParentalControls.xml",
        _addon_path(ui),
        "Default",
        "1080i",
        panel=panel,
        loader=loader,
        saver=saver,
        refetch=refetch,
        notify=notify,
    )
    # Kodi builds the window from the XML name. Set the fields again so a
    # WindowXML that drops extra constructor arguments still has them.
    dialog.panel = panel
    dialog.loader = loader
    dialog.saver = saver
    dialog.refetch = refetch
    dialog.notify = notify
    dialog.doModal()
    return dialog


def open_settings_parental(ui):
    """Settings action. No title heading. Save and Discard sit at the bottom."""
    return open_parental_dialog(ui, player=False)
