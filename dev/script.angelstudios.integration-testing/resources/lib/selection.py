"""Names for one check, a bundle of them, or every caption check.

A leaf is one check. A bundle runs its leaves in order. all runs every caption
leaf once. The other bundles are separate, so all does not open them.
sign-in runs first on every selection and is not one of the watched plays.
The leaf names here match the @register names in resources/lib/tests.
"""

SIGN_IN = "sign-in"

LEAVES = (
    "captions-english",
    "captions-off",
    "captions-none",
    "captions-spanish",
    "captions-forced-only",
    "no-captions",
    "hearing-impaired-on",
    "hearing-impaired-off",
)

# Not part of LEAVES. all stays the caption run.
WATCHLIST = (
    "watchlist-hidden",
    "watchlist-shown",
    "watchlist-matches",
    "watchlist-open",
    "watchlist-add-remove",
)

# Not part of LEAVES. This bundle does not open a torch and does not send a vote.
GUILD = (
    "guild-menu",
    "guild-list",
)

# Not part of LEAVES. These bundles do not play a torch or install Widevine.
CATALOG = (
    "catalog-movies",
    "catalog-series",
    "catalog-specials",
)
FOLDERS = ("folders-toggles",)
# Not part of LEAVES. Opens Discover and compares it with Angel. Does not play.
DISCOVER = (
    "discover-order",
    "discover-rows",
    "discover-standard",
    "discover-top10",
    "discover-banners",
    "discover-continue",
    "discover-watchlist",
    "discover-unavailable",
)
CONTINUE = (
    "continue-list",
    "resume-saved",
)
PLAYBACK = ("playback-movie",)
TITLE_TAGS = ("title-tags",)
MAINTENANCE = (
    "clear-cache",
    "clear-debug",
)
AUTH = ("auth-refresh",)
# Signs out, then signs back in. Not part of the caption run.
SIGNED_OUT = ("signed-out",)
# Opens the category list, then checks which plays offer the control.
# It does not save Skip or Allow. Not part of the caption run.
PARENTAL = (
    "parental-list",
    "parental-offer",
)
# Writes one category on the signed-in account, checks the next session,
# and puts that category back. It does not play a video.
PARENTAL_SAVE = ("parental-save",)

GROUPS = {
    "all": LEAVES,
    "watchlist": WATCHLIST,
    "guild": GUILD,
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
    "captions": (
        "captions-english",
        "captions-off",
        "captions-none",
        "captions-spanish",
        "captions-forced-only",
    ),
    "preferences": (
        "captions-none",
        "captions-spanish",
        "captions-forced-only",
    ),
    "hearing-impaired": (
        "hearing-impaired-on",
        "hearing-impaired-off",
    ),
}


def expand(name):
    """Return the plays for a name, or None when the name is unknown.

    sign-in has no play. The runner still runs that check before the plays.
    """
    if name == SIGN_IN:
        return []
    if name in GROUPS:
        return list(GROUPS[name])
    if name in LEAVES:
        return [name]
    for leaves in GROUPS.values():
        if name in leaves:
            return [name]
    return None


def run_order(name):
    """Return sign-in plus the plays, or None when the name is unknown."""
    if name == SIGN_IN:
        return [SIGN_IN]
    plays = expand(name)
    if plays is None:
        return None
    return [SIGN_IN] + list(plays)


def known_names():
    """Return every name a run can ask for, in alphabetical order."""
    names = set(LEAVES) | set(GROUPS) | {SIGN_IN}
    for leaves in GROUPS.values():
        names.update(leaves)
    return sorted(names)
