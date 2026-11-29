"""Decide what a parental-control save changed.

Nothing here imports xbmc or plays a video. A session address is read only
to pull the filter list out of it. The address is not returned or logged.
"""

import base64
import json
from urllib.parse import parse_qsl, urlsplit

LANGUAGE = "en"
_SOUND_OF_FREEDOM = "6e5bae7e-c0b5-4003-b3d4-871ca410d8f4"
_MISSING = "The session did not include a filter list."

PREFERENCES_QUERY = """
query getSkipCategoryPreferences($language: String!, $id: String) {
  user {
    parentalControlPreferences(language: $language, contentId: $id) {
      id
      displayTitle
      parentId
      skipped
      occurrenceTotalCount
    }
  }
}
"""

UPDATE_MUTATION = """
mutation updateSkipCategoryPreferences(
  $language: String!
  $updates: [ParentalControlPreferenceUpdateInput!]!
  $contentId: String
) {
  updateParentalControlPreferences(language: $language, updates: $updates, contentId: $contentId) {
    id
    skipped
  }
}
"""

SESSION_MUTATION = """
mutation createStreamingSession($input: CreateStreamingSessionInput!) {
  createStreamingSession(input: $input) {
    url
  }
}
"""


def preference_variables():
    """Sound of Freedom. That title offers English parental controls."""
    return {"language": LANGUAGE, "id": _SOUND_OF_FREEDOM}


def update_variables(category_id, skipped):
    """One account choice for Sound of Freedom."""
    return {
        "language": LANGUAGE,
        "contentId": _SOUND_OF_FREEDOM,
        "updates": [{"categoryId": _update_id(category_id), "skipped": skipped is True}],
    }


def session_variables():
    """The same session arguments the player sends. No category list."""
    return {
        "input": {
            "contentId": _SOUND_OF_FREEDOM,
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


def preferences_from(data):
    """Return the category list, or None when Angel did not send one."""
    user = data.get("user") if isinstance(data, dict) else None
    preferences = user.get("parentalControlPreferences") if isinstance(user, dict) else None
    if not isinstance(preferences, list):
        return None
    return preferences


def leaf_choice(preferences):
    """One category with no children. A title that uses it wins over one that does not."""
    if not isinstance(preferences, list):
        return None
    parents = set()
    for item in preferences:
        if not isinstance(item, dict):
            continue
        parent_id = item.get("parentId")
        if parent_id not in (None, ""):
            parents.add(str(parent_id))
    leaves = []
    for item in preferences:
        if not isinstance(item, dict) or not isinstance(item.get("skipped"), bool):
            continue
        ident = item.get("id")
        if ident in (None, "", 0, "0") or str(ident) in parents:
            continue
        title = item.get("displayTitle") if isinstance(item.get("displayTitle"), str) else ""
        leaves.append(
            {
                "id": ident,
                "skipped": item["skipped"],
                "title": title,
                "occurrences": _count(item.get("occurrenceTotalCount")),
            }
        )
    if not leaves:
        return None
    occurring = [leaf for leaf in leaves if leaf["occurrences"] > 0]
    pool = occurring or leaves
    pool.sort(key=lambda leaf: str(leaf["id"]))
    return pool[0]


def skipped_of(preferences, category_id):
    """Return that category's Skip flag, or None when the list does not have it."""
    if not isinstance(preferences, list):
        return None
    for item in preferences:
        if isinstance(item, dict) and _same(item.get("id"), category_id) and isinstance(item.get("skipped"), bool):
            return item["skipped"]
    return None


def filters_from_session(data):
    """Return the skipped category ids carried by Angel's session.

    The session address stays in this function.
    """
    session = data.get("createStreamingSession") if isinstance(data, dict) else None
    url = session.get("url") if isinstance(session, dict) else None
    if not isinstance(url, str) or not url:
        raise ValueError(_MISSING)
    token = dict(parse_qsl(urlsplit(url).query, keep_blank_values=True)).get("session")
    parts = token.split(".") if isinstance(token, str) else []
    if len(parts) < 2:
        raise ValueError(_MISSING)
    try:
        pad = "=" * (-len(parts[1]) % 4)
        payload = json.loads(base64.urlsafe_b64decode(parts[1] + pad))
    except Exception as exc:
        raise ValueError(_MISSING) from exc
    filters = payload.get("parental_controls") if isinstance(payload, dict) else None
    if not isinstance(filters, list):
        raise ValueError(_MISSING)
    return filters


def carries(filters, category_id, skipped):
    """True when a skipped category is listed and an allowed category is not."""
    present = any(_same(item, category_id) for item in filters) if isinstance(filters, list) else False
    return present is (skipped is True)


def _update_id(category_id):
    text = str(category_id)
    if text.isdigit():
        return int(text)
    return category_id


def _count(value):
    if isinstance(value, bool) or value in (None, ""):
        return 0
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return 0


def _same(left, right):
    return str(left) == str(right)
