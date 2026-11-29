"""Ask Kodi to open Discover and compare it with Angel.

KODI_DISCOVER_TEST picks the name. The default is discover. The check puts
the folder settings back. It does not play a video. Coming Soon, In Theaters,
and Cast Your Vote are not opened.

Run this with `make kodi-test-discover` from the addon repo. A Kodi that is
already open is left open. Angel has to be signed in.

This file is not part of `make unittest`.
"""

import os

from live_run import assert_bundle

_NAME = os.environ.get("KODI_DISCOVER_TEST") or "discover"


def test_discover_in_kodi(running_kodi):
    del running_kodi
    assert_bundle(_NAME, 300)
