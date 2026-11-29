"""Ask Kodi to open parental controls, then play two titles.

KODI_PARENTAL_TEST picks the name. The default is parental. The list check
does not save Skip or Allow. Sound of Freedom and Tuttle Twins S1E1 each
start and stop. The first offers Parental Controls. The second does not.

parental-save does not play a video. It flips one category on the signed-in
account, checks that Angel's next session carries that choice, and puts the
category back.

Run this with `make kodi-test-parental` from the addon repo. A Kodi that is
already open is left open. Angel has to be signed in.

This file is not part of `make unittest`.
"""

import os

from live_run import assert_bundle

_NAME = os.environ.get("KODI_PARENTAL_TEST") or "parental"


def test_parental_controls_in_kodi(running_kodi):
    del running_kodi
    assert_bundle(_NAME, 300)
