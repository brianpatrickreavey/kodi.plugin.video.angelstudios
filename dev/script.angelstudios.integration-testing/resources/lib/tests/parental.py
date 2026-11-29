"""Parental controls in Kodi.

The list opens from settings and closes without saving. Sound of Freedom
offers the control. Tuttle Twins S1E1 does not. Neither play saves a choice.
"""

from urllib.parse import urlencode

from angel_read import graphql
from listing import public_error
from parental_expect import (
    PREFERENCES_QUERY,
    SESSION_MUTATION,
    UPDATE_MUTATION,
    carries,
    filters_from_session,
    leaf_choice,
    preference_variables,
    preferences_from,
    session_variables,
    skipped_of,
    update_variables,
)
from runner import register

_PLUGIN = "plugin://plugin.video.angelstudios/?"
_STATE = "angel.parental.state"
_ROWS = "angel.parental.rows"
_OFFER = "angel.parental"
_CLOSE = "angel.parental.close"
_FAILED = "We couldn't load your parental controls."
_SOUND_OF_FREEDOM = (
    "movies",
    "sound-of-freedom",
    "6e5bae7e-c0b5-4003-b3d4-871ca410d8f4",
)
_TUTTLE = (
    "series",
    "tuttle-twins",
    "2f3d0382-ea82-4cdc-958e-84fbadadc710",
)


def _play_url(content_type, slug, guid):
    return _PLUGIN + urlencode(
        {
            "action": "play_episode",
            "content_type": content_type,
            "project_slug": slug,
            "episode_guid": guid,
        }
    )


def _home():
    import xbmcgui  # type: ignore

    return xbmcgui.Window(10000)


@register("parental-list")
def parental_list(kodi):
    """The account category list opens and closes. Nothing is saved."""
    import xbmc  # type: ignore

    home = _home()
    home.setProperty(_CLOSE, "")
    home.setProperty(_STATE, "")
    opened = False
    try:
        xbmc.executebuiltin(
            "RunPlugin(plugin://plugin.video.angelstudios/?action=parental_controls)",
            False,
        )
        state = kodi.wait(lambda: _settled(home), 30)
        if state == "error":
            kodi.check("parental-list", False, "The category list did not load.")
        elif state not in ("ready", "empty"):
            kodi.check("parental-list", False, "The category list did not open.")
        elif state == "ready" and not home.getProperty(_ROWS).strip():
            kodi.check("parental-list", False, "The category list was empty.")
        elif _FAILED in home.getProperty("angel.parental.message"):
            kodi.check("parental-list", False, "The category list reported a load failure.")
        else:
            opened = True
    except Exception as exc:
        kodi.check("parental-list", False, f"The category list failed ({type(exc).__name__}).")
    finally:
        closed = _close_parental_list(kodi, home)
    if not opened:
        return
    if closed:
        kodi.check("parental-list", True, "The category list opened and closed. No choice was saved.")
    else:
        kodi.check("parental-list", False, "The category list stayed open.")


def _close_parental_list(kodi, home):
    """Close the dialog, then clear the request so the next dialog stays open."""
    try:
        home.setProperty(_CLOSE, "1")
        closed = kodi.wait(lambda: home.getProperty(_STATE) == "", 15)
    except Exception:
        closed = None
    try:
        home.setProperty(_CLOSE, "")
    except Exception:
        return False
    return closed is True


def _settled(home):
    state = home.getProperty(_STATE)
    if state in ("ready", "empty", "error"):
        return state
    return None


@register("parental-offer")
def parental_offer(kodi):
    """Sound of Freedom offers the control. Tuttle Twins does not."""
    home = _home()
    if not _offer(kodi, home, _SOUND_OF_FREEDOM, True):
        _stop(kodi)
        return
    if not _offer(kodi, home, _TUTTLE, False):
        _stop(kodi)
        return
    kodi.check(
        "parental-offer",
        True,
        "Sound of Freedom offers Parental Controls. Tuttle Twins does not.",
    )


def _offer(kodi, home, title, expected):
    content_type, slug, guid = title
    home.setProperty(_OFFER, "")
    try:
        kodi.open_video(_play_url(content_type, slug, guid))
        found = kodi.wait(lambda: _offer_state(kodi, home), 60)
    except Exception as exc:
        kodi.check("parental-offer", False, f"{slug} failed ({type(exc).__name__}).")
        return False
    finally:
        _stop(kodi)
    if found == "dialog":
        kodi.check("parental-offer", False, f"{slug} opened a dialog. Playback was stopped.")
        return False
    if found is None:
        kodi.check("parental-offer", False, f"{slug} did not start.")
        return False
    offered = isinstance(found, str) and found.startswith("Parental Controls")
    if expected and not offered:
        kodi.check("parental-offer", False, f"{slug} did not offer Parental Controls.")
        return False
    if not expected and found != "off":
        kodi.check("parental-offer", False, f"{slug} offered Parental Controls.")
        return False
    return True


def _offer_state(kodi, home):
    if kodi.blocking_dialog():
        return "dialog"
    value = home.getProperty(_OFFER)
    if value == "off":
        return value
    if isinstance(value, str) and value.startswith("Parental Controls"):
        return value
    return None


def _stop(kodi):
    try:
        kodi.stop()
    except Exception as exc:
        kodi.check("parental-offer-stop", False, f"Could not stop playback ({type(exc).__name__}).")


@register("parental-save")
def parental_save(kodi):
    """Flip one category, check the next session, and put the choice back.

    This writes the signed-in Angel account. It does not play the video.
    """
    failure = None
    choice = None
    original = None
    try:
        failure, choice, original = _flip_and_check()
    except Exception as exc:
        failure = public_error(exc)
    restore_failure = None
    if choice is not None and isinstance(original, bool):
        try:
            restore_failure = _restore(choice, original)
        except Exception as exc:
            restore_failure = public_error(exc)
    if failure and restore_failure:
        kodi.check("parental-save", False, f"{failure} {restore_failure}")
    elif failure:
        kodi.check("parental-save", False, failure)
    elif restore_failure:
        kodi.check("parental-save", False, restore_failure)
    else:
        kodi.check(
            "parental-save",
            True,
            "The saved choice is on the new session. The account choice was put back.",
        )


def _flip_and_check():
    """Return (failure, choice, original). choice is set only after a save was sent."""
    preferences, error = _preferences()
    if error:
        return error, None, None
    choice = leaf_choice(preferences)
    if choice is None:
        return "There is no category to flip.", None, None
    flipped = not choice["skipped"]
    error = _save(choice["id"], flipped)
    if error:
        return error, choice, choice["skipped"]
    again, error = _preferences()
    if error:
        return error, choice, choice["skipped"]
    if skipped_of(again, choice["id"]) is not flipped:
        return "The saved choice did not read back.", choice, choice["skipped"]
    filters, error = _filters()
    if error:
        return error, choice, choice["skipped"]
    if not carries(filters, choice["id"], flipped):
        return "The new session did not carry the saved choice.", choice, choice["skipped"]
    return None, choice, choice["skipped"]


def _restore(choice, original):
    """Put the category back and check the following session."""
    error = _save(choice["id"], original)
    if error:
        return "The account choice was not put back."
    preferences, error = _preferences()
    if error or skipped_of(preferences, choice["id"]) is not original:
        return "The account choice was not put back."
    filters, error = _filters()
    if error or not carries(filters, choice["id"], original):
        return "The restored choice is not on the next session."
    return None


def _preferences():
    data, error = graphql(PREFERENCES_QUERY, preference_variables())
    if error:
        return None, error
    preferences = preferences_from(data)
    if preferences is None:
        return None, "Angel did not return the category list."
    return preferences, None


def _save(category_id, skipped):
    _data, error = graphql(UPDATE_MUTATION, update_variables(category_id, skipped))
    return error or None


def _filters():
    data, error = graphql(SESSION_MUTATION, session_variables())
    if error:
        return None, error
    try:
        return filters_from_session(data), None
    except ValueError as exc:
        return None, str(exc)
