"""Signed-in playback uses Angel's streaming session. The address is not logged."""

import copy
from urllib.parse import parse_qsl, urlsplit
from unittest.mock import MagicMock, patch

from resources.lib import parental
from resources.lib.kodi_playback_handler import _WatchProgressPlayer
from .unittest_data import MOCK_EPISODE_DATA, MOCK_PROJECT_DATA, episode_data

_SESSION_URL = "https://cdn.example/secret-session.mpd"


def _session(drm=False):
    return {
        "data": {
            "createStreamingSession": {
                "url": _SESSION_URL,
                "drmRequired": drm,
                "drmLicenseUrl": "https://license.example/key",
                "drmCertificateUrl": "",
            }
        },
        "errors": [],
        "network": False,
    }


def _sign_in(angel):
    angel.auth_core.validate_session.return_value = True
    angel.parental_availability.return_value = ["en"]
    angel.fetch_parental_preferences.return_value = {
        "data": {
            "user": {
                "parentalControlPreferences": [
                    {
                        "id": "action",
                        "displayTitle": "Action",
                        "parentId": None,
                        "skipped": False,
                        "skippedCount": 3,
                        "totalCount": 12,
                        "occurrenceTotalCount": 0,
                    }
                ]
            }
        },
        "errors": [],
        "network": False,
    }


def _logged(logger):
    return " ".join(str(call.args[0]) for call in logger.info.call_args_list if call.args)


def test_signed_in_playback_uses_the_session_and_does_not_log_it(ui_interface):
    ui, logger, angel = ui_interface
    _sign_in(angel)
    angel.create_streaming_session.return_value = _session()
    ui.playback_handler._catalog_content_type = "movies"

    with patch("xbmcplugin.setResolvedUrl") as resolve:
        ui.play_video(episode_data=MOCK_EPISODE_DATA)

    assert resolve.call_args[0][1] is True
    item = resolve.call_args.kwargs["listitem"]
    item.setPath.assert_any_call(_SESSION_URL)
    item.addContextMenuItems.assert_called_once()
    label, command = item.addContextMenuItems.call_args[0][0][0]
    assert label == "Parental Controls (3 of 12 applied.)"
    assert command == "NotifyAll(plugin.video.angelstudios,parental_controls)"
    assert _SESSION_URL not in _logged(logger)
    assert "Playing streaming session" in _logged(logger)
    angel.create_streaming_session.assert_called_once()
    sent = angel.create_streaming_session.call_args[0][0]
    assert sent == MOCK_EPISODE_DATA["episode"]["guid"]


def test_the_episode_menu_opens_that_episodes_dialog(ui_interface):
    ui, _logger, angel = ui_interface
    _sign_in(angel)
    sample = episode_data()
    episode = sample["episode"]
    project = sample["project"]

    with patch("xbmcgui.ListItem") as list_item_cls:
        row = MagicMock()
        list_item_cls.return_value = row
        row.getVideoInfoTag.return_value = MagicMock()
        ui.menu_handler._create_list_item_from_episode(
            episode, project=project, content_type="movies", is_playback=False
        )

    row.addContextMenuItems.assert_called_once()
    label, command = row.addContextMenuItems.call_args[0][0][0]
    assert label == "Parental Controls (3 of 12 applied.)"
    assert command.startswith("RunPlugin(") and command.endswith(")")
    plugin_url = command.removeprefix("RunPlugin(").removesuffix(")")
    query = dict(parse_qsl(urlsplit(plugin_url).query))
    assert query["action"] == "parental_controls"
    assert query["episode_guid"] == episode["guid"]
    assert query["project_name"] == project["name"]
    assert query["title_name"] == episode["subtitle"]
    assert "NotifyAll" not in command


def test_the_playlist_row_gets_the_playback_menu(ui_interface):
    ui, logger, angel = ui_interface
    _sign_in(angel)
    angel.create_streaming_session.return_value = _session()
    ui.playback_handler._catalog_content_type = "movies"
    row = MagicMock()
    playlist = MagicMock()
    playlist.size.return_value = 1
    playlist.getposition.return_value = 0
    playlist.__getitem__.return_value = row

    with (
        patch("xbmcplugin.setResolvedUrl"),
        patch("xbmc.PlayList", return_value=playlist),
    ):
        ui.play_video(episode_data=MOCK_EPISODE_DATA)

    row.addContextMenuItems.assert_called_once()
    label, command = row.addContextMenuItems.call_args[0][0][0]
    assert label == "Parental Controls (3 of 12 applied.)"
    assert command == "NotifyAll(plugin.video.angelstudios,parental_controls)"
    assert "Parental controls added to the playlist row" in _logged(logger)


def test_a_failed_session_does_not_fall_back_to_the_title_url(ui_interface):
    ui, logger, angel = ui_interface
    _sign_in(angel)
    angel.create_streaming_session.return_value = {"network": True}
    ui.playback_handler._catalog_content_type = "movies"

    with (
        patch("xbmcplugin.setResolvedUrl") as resolve,
        patch.object(ui, "show_error") as show_error,
    ):
        assert ui.play_video(episode_data=MOCK_EPISODE_DATA) is False

    assert resolve.call_args[0][1] is False
    show_error.assert_called_once_with(parental.CANNOT_PLAY)
    assert _SESSION_URL not in _logged(logger)
    assert "Playing stream:" not in _logged(logger)


def test_drm_without_widevine_does_not_play(ui_interface):
    ui, logger, angel = ui_interface
    _sign_in(angel)
    angel.create_streaming_session.return_value = _session(drm=True)
    ui.playback_handler._catalog_content_type = "series"

    with (
        patch("xbmcplugin.setResolvedUrl") as resolve,
        patch.object(ui.playback_handler, "widevine_ready", return_value=False),
        patch.object(ui, "show_error") as show_error,
    ):
        assert ui.play_video(episode_data=MOCK_EPISODE_DATA) is False

    assert resolve.call_args[0][1] is False
    show_error.assert_called_once_with(parental.DRM_NOT_INSTALLED)
    assert _SESSION_URL not in _logged(logger)


def test_a_signed_out_play_keeps_the_title_url(ui_interface):
    ui, logger, angel = ui_interface
    angel.auth_core.validate_session.return_value = False
    ui.playback_handler._catalog_content_type = "movies"

    with patch("xbmcplugin.setResolvedUrl") as resolve:
        ui.play_video(episode_data=MOCK_EPISODE_DATA)

    angel.create_streaming_session.assert_not_called()
    assert resolve.call_args[0][1] is True
    assert "Playing streaming session" not in _logged(logger)


def test_signed_in_playback_without_a_title_url_still_starts(ui_interface):
    ui, logger, angel = ui_interface
    _sign_in(angel)
    project = copy.deepcopy(MOCK_PROJECT_DATA["single_season_project"])
    episode = project["seasons"][0]["episodes"][0]
    episode["source"] = None

    with (
        patch.object(ui, "_get_project", return_value=project),
        patch.object(ui.playback_handler, "play_video") as play_video,
        patch.object(ui, "show_error") as show_error,
    ):
        ui.play_episode(episode["guid"], project["slug"], content_type="movies")

    play_video.assert_called_once()
    show_error.assert_not_called()


def test_signed_out_cache_miss_reads_the_project_without_signing_in(ui_interface):
    ui, logger, angel = ui_interface
    angel.auth_core.validate_session.return_value = False
    project = copy.deepcopy(MOCK_PROJECT_DATA["single_season_project"])
    angel.get_public_project.return_value = project
    episode = project["seasons"][0]["episodes"][0]

    with (
        patch.object(ui, "_get_project", return_value=None),
        patch.object(ui.playback_handler, "play_video") as play_video,
    ):
        ui.play_episode(episode["guid"], project["slug"], content_type="movies")

    angel.get_public_project.assert_called_once_with(project["slug"])
    play_video.assert_called_once()


def test_replacing_a_stream_does_not_end_the_watch():
    player = _WatchProgressPlayer()
    player.replacing = True
    player.onPlayBackStopped()
    assert player.stopped is not True
    assert player.ended is not True

    player.replacing = False
    player.seen_target = True
    player.getTime = MagicMock(return_value=12)
    player.onPlayBackStopped()
    assert player.stopped is True
    assert player.stop_position == 12


def _playlist_row():
    row = MagicMock()
    row.getVideoInfoTag.return_value = MagicMock()
    playlist = MagicMock()
    playlist.size.return_value = 1
    playlist.getposition.return_value = 0
    playlist.__getitem__.return_value = row
    return playlist, row


def _serpent_row():
    return {
        "title": "The Serpent Strikes",
        "plot": "A plot.",
        "season": 1,
        "episode": 2,
        "duration": 3227,
        "art": {
            "poster": "https://images.example/poster.jpg",
            "thumb": "https://images.example/poster.jpg",
            "icon": "https://images.example/poster.jpg",
        },
    }


class _StartedPlayer:
    """Playing flag flips on once, then off, so the watch ends on the next check."""

    def __init__(self):
        self.stopped = False
        self.ended = False
        self.paused = False
        self._playing = [False, True, False]

    def isPlayingVideo(self):
        if not self._playing:
            return False
        return self._playing.pop(0)

    def getTime(self):
        return 10

    def seekTime(self, _seconds):
        return None


class _QuietMonitor:
    def abortRequested(self):
        return False

    def waitForAbort(self, _seconds):
        return False


def test_the_playing_row_gets_the_episode_and_the_menu(ui_interface):
    ui, logger, _angel = ui_interface
    handler = ui.playback_handler
    handler._parental_label = "Parental Controls (3 of 12 applied.)"
    handler._playing_row = _serpent_row()
    playlist, row = _playlist_row()

    with patch("xbmc.PlayList", return_value=playlist):
        handler._fill_playing_playlist_row()

    info = row.getVideoInfoTag.return_value
    row.setLabel.assert_called_once_with("The Serpent Strikes")
    info.setTitle.assert_called_once_with("The Serpent Strikes")
    info.setPlot.assert_called_once_with("A plot.")
    info.setSeason.assert_called_once_with(1)
    info.setEpisode.assert_called_once_with(2)
    info.setDuration.assert_called_once_with(3227)
    row.setArt.assert_called_once_with(_serpent_row()["art"])
    label, command = row.addContextMenuItems.call_args[0][0][0]
    assert label == "Parental Controls (3 of 12 applied.)"
    assert command == "NotifyAll(plugin.video.angelstudios,parental_controls)"
    assert "Playing row filled, parental controls included" in _logged(logger)


def test_the_playing_row_is_filled_when_english_is_not_offered(ui_interface):
    ui, logger, _angel = ui_interface
    handler = ui.playback_handler
    handler._parental_label = None
    handler._playing_row = {
        "title": "The Wolves Circle",
        "plot": "Wolves plot.",
        "season": 1,
        "episode": 1,
        "duration": 3104,
        "art": {"poster": "https://images.example/wolves.jpg"},
    }
    playlist, row = _playlist_row()

    with patch("xbmc.PlayList", return_value=playlist):
        handler._fill_playing_playlist_row()

    row.setLabel.assert_called_once_with("The Wolves Circle")
    row.getVideoInfoTag.return_value.setPlot.assert_called_once_with("Wolves plot.")
    row.setArt.assert_called_once()
    row.addContextMenuItems.assert_not_called()
    assert "Playing row filled" in _logged(logger)
    assert "parental controls included" not in _logged(logger)


def test_a_missing_playlist_leaves_the_playing_row(ui_interface):
    ui, logger, _angel = ui_interface
    handler = ui.playback_handler
    handler._parental_label = "Parental Controls"
    handler._playing_row = _serpent_row()
    playlist = MagicMock()
    playlist.size.return_value = MagicMock()

    with patch("xbmc.PlayList", return_value=playlist):
        handler._fill_playing_playlist_row()

    assert "Playing row was left as it was" in _logged(logger)
    assert "Playing row filled" not in _logged(logger)


def test_remember_playing_row_keeps_the_name_picture_and_description(ui_interface):
    ui, _logger, _angel = ui_interface
    item = MagicMock()
    item.getArt.side_effect = lambda key: {"poster": "https://images.example/poster.jpg"}.get(key, "")
    episode = {
        "name": "The Serpent Strikes",
        "subtitle": "The Serpent Strikes",
        "description": "A plot.",
        "episodeNumber": 2,
        "seasonNumber": 1,
        "source": {"duration": 3227, "url": "https://cdn.example/secret-session.mpd"},
    }

    ui.playback_handler._remember_playing_row(item, episode)

    fields = ui.playback_handler._playing_row
    assert fields["title"] == "The Serpent Strikes"
    assert fields["plot"] == "A plot."
    assert fields["season"] == 1
    assert fields["episode"] == 2
    assert fields["duration"] == 3227
    assert fields["art"]["poster"] == "https://images.example/poster.jpg"
    assert fields["art"]["thumb"] == "https://images.example/poster.jpg"
    assert "secret-session" not in str(fields)


def test_play_remembers_the_row_until_the_picture_starts(ui_interface):
    ui, _logger, angel = ui_interface
    _sign_in(angel)
    angel.create_streaming_session.return_value = _session()
    ui.playback_handler._catalog_content_type = "series"
    episode = episode_data()
    episode["episode"]["subtitle"] = "The Serpent Strikes"
    episode["episode"]["description"] = "A plot."
    episode["episode"]["episodeNumber"] = 2
    episode["episode"]["seasonNumber"] = 1
    episode["episode"]["source"]["duration"] = 3227

    with patch("xbmcplugin.setResolvedUrl"):
        ui.play_video(episode_data=episode)

    fields = ui.playback_handler._playing_row
    assert fields["title"] == "The Serpent Strikes"
    assert fields["plot"] == "A plot."
    assert fields["season"] == 1
    assert fields["episode"] == 2
    assert fields["duration"] == 3227
    assert _SESSION_URL not in str(fields)


def test_the_playing_row_is_filled_once_the_picture_starts(ui_interface):
    ui, logger, _angel = ui_interface
    handler = ui.playback_handler
    handler._parental_label = "Parental Controls (1 of 2 applied.)"
    handler._playing_row = _serpent_row()
    playlist, row = _playlist_row()

    with (
        patch("xbmc.PlayList", return_value=playlist),
        patch("xbmc.Monitor", return_value=_QuietMonitor()),
        patch.object(handler, "_apply_captions"),
    ):
        handler._monitor_watch_progress("title-guid", None, None, player=_StartedPlayer())

    row.setLabel.assert_called_once_with("The Serpent Strikes")
    row.addContextMenuItems.assert_called_once()
    assert "Playing row filled, parental controls included" in _logged(logger)


def test_the_playing_row_write_can_be_turned_off(ui_interface, monkeypatch):
    ui, logger, _angel = ui_interface
    handler = ui.playback_handler
    handler._parental_label = "Parental Controls (1 of 2 applied.)"
    handler._playing_row = _serpent_row()
    playlist, row = _playlist_row()
    module = __import__(type(handler).__module__, fromlist=["_FILL_PLAYING_ROW"])
    monkeypatch.setattr(module, "_FILL_PLAYING_ROW", False)

    with (
        patch("xbmc.PlayList", return_value=playlist),
        patch("xbmc.Monitor", return_value=_QuietMonitor()),
        patch.object(handler, "_apply_captions"),
    ):
        handler._monitor_watch_progress("title-guid", None, None, player=_StartedPlayer())

    row.setLabel.assert_not_called()
    row.addContextMenuItems.assert_not_called()
    assert "Playing row filled" not in _logged(logger)


class _ReplacePlayer:
    """Records play() and reports the new session once that address is stored."""

    def __init__(self):
        self.stopped = False
        self.paused = True
        self.replacing = False
        self.seen_target = False
        self.av_started = False
        self.stream_file = None
        self.expected_file = "plugin://plugin.video.angelstudios/?action=play_episode"
        self.played = None
        self.sought = None

    def play(self, *args):
        self.played = args
        self.av_started = True

    def isPlayingVideo(self):
        return True

    def getPlayingFile(self):
        return self.stream_file

    def seekTime(self, seconds):
        self.sought = seconds

    def getTime(self):
        return 57


def test_save_and_watch_starts_the_new_session_at_the_paused_second(ui_interface):
    ui, logger, angel = ui_interface
    angel.create_streaming_session.return_value = _session()
    player = _ReplacePlayer()
    item = MagicMock()

    with (
        patch("xbmcgui.ListItem", return_value=item),
        patch.object(ui.playback_handler, "_prepare_session_item", return_value=True),
        patch.object(ui.playback_handler, "_add_parental_menu"),
        patch.object(ui.playback_handler, "_apply_captions"),
    ):
        ui.playback_handler._replace_with_session(
            player,
            "episode-guid-1",
            57,
            "Parental Controls (1 of 2 applied.)",
            _QuietMonitor(),
        )

    assert player.played == (_SESSION_URL, item)
    item.setProperty.assert_any_call("StartOffset", "57.0")
    assert player.sought == 57.0
    assert player.paused is False
    assert player.replacing is False
    assert _SESSION_URL not in _logged(logger)
    angel.create_streaming_session.assert_called_once_with("episode-guid-1")


def test_save_and_watch_does_not_seek_the_paused_episode(ui_interface):
    ui, _logger, angel = ui_interface
    angel.create_streaming_session.return_value = _session()
    player = _ReplacePlayer()
    player.av_started = False
    checks = {"count": 0}

    def playing_file():
        checks["count"] += 1
        if checks["count"] < 3:
            return player.expected_file
        player.av_started = True
        return player.stream_file

    player.getPlayingFile = playing_file
    player.play = lambda *args: setattr(player, "played", args)

    with (
        patch("xbmcgui.ListItem", return_value=MagicMock()),
        patch.object(ui.playback_handler, "_prepare_session_item", return_value=True),
        patch.object(ui.playback_handler, "_add_parental_menu"),
        patch.object(ui.playback_handler, "_apply_captions"),
    ):
        ui.playback_handler._replace_with_session(
            player,
            "episode-guid-1",
            57,
            "Parental Controls",
            _QuietMonitor(),
        )

    assert player.sought == 57.0
    assert checks["count"] >= 3


def test_a_rejected_restart_does_not_stop_the_watch(ui_interface):
    ui, logger, angel = ui_interface
    angel.create_streaming_session.return_value = _session()
    player = _ReplacePlayer()
    player.stream_file = "https://cdn.example/already-playing.mpd"

    def reject(*_args):
        raise TypeError("Failed to convert to input type to either a std::string or a p.PlayList")

    player.play = reject

    with (
        patch("xbmcgui.ListItem", return_value=MagicMock()),
        patch.object(ui.playback_handler, "_prepare_session_item", return_value=True),
        patch.object(ui.playback_handler, "_add_parental_menu"),
    ):
        ui.playback_handler._replace_with_session(
            player,
            "episode-guid-1",
            57,
            "Parental Controls",
            _QuietMonitor(),
        )

    assert player.sought is None
    assert player.paused is True
    assert player.replacing is False
    assert player.stream_file == "https://cdn.example/already-playing.mpd"
    assert "The filtered stream did not start (TypeError)" in " ".join(
        str(call.args[0]) for call in logger.warning.call_args_list if call.args
    )


def test_a_restart_that_never_starts_keeps_the_paused_stream(ui_interface):
    ui, _logger, angel = ui_interface
    angel.create_streaming_session.return_value = _session()
    player = _ReplacePlayer()
    player.stream_file = "https://cdn.example/already-playing.mpd"

    def play(*args):
        player.played = args
        player.stopped = True
        player.av_started = False

    player.play = play
    player.getPlayingFile = lambda: "https://cdn.example/already-playing.mpd"

    with (
        patch("xbmcgui.ListItem", return_value=MagicMock()),
        patch.object(ui.playback_handler, "_prepare_session_item", return_value=True),
        patch.object(ui.playback_handler, "_add_parental_menu"),
    ):
        ui.playback_handler._replace_with_session(
            player,
            "episode-guid-1",
            57,
            "Parental Controls",
            _QuietMonitor(),
        )

    assert player.stream_file == "https://cdn.example/already-playing.mpd"
    assert player.sought is None


def test_discard_after_a_partial_save_does_not_restart(ui_interface):
    ui, _logger, angel = ui_interface
    player = _ReplacePlayer()
    dialog = MagicMock()
    dialog.panel.changed = True
    dialog.panel.restart = False

    with (
        patch("parental_dialog.open_parental_dialog", return_value=dialog),
        patch.object(ui.playback_handler, "_replace_with_session") as replace,
    ):
        ui.playback_handler._open_parental_controls(player, "episode-guid-1", _QuietMonitor())

    replace.assert_not_called()
    angel.create_streaming_session.assert_not_called()


def test_a_finished_save_restarts_from_the_paused_second(ui_interface):
    ui, _logger, _angel = ui_interface
    player = _ReplacePlayer()
    monitor = _QuietMonitor()
    dialog = MagicMock()
    dialog.panel.restart = True
    dialog.panel.control_label.return_value = "Parental Controls (1 of 2 applied.)"

    with (
        patch("parental_dialog.open_parental_dialog", return_value=dialog),
        patch.object(ui.playback_handler, "_replace_with_session") as replace,
    ):
        ui.playback_handler._open_parental_controls(player, "episode-guid-1", monitor)

    replace.assert_called_once_with(
        player,
        "episode-guid-1",
        57,
        "Parental Controls (1 of 2 applied.)",
        monitor,
    )


def test_catalog_session_does_not_force_the_software_widevine_cap(ui_interface):
    ui, logger, angel = ui_interface
    _sign_in(angel)
    angel.create_streaming_session.return_value = _session(drm=True)
    ui.playback_handler._catalog_content_type = "movies"
    seen = {}

    def apply(list_item, manifest_type, widevine=None, stream_url=None, software_widevine_cap=True, force_isa=False):
        seen["software_widevine_cap"] = software_widevine_cap
        seen["force_isa"] = force_isa
        seen["manifest_type"] = manifest_type

    with (
        patch("xbmcplugin.setResolvedUrl"),
        patch.object(ui.playback_handler, "widevine_ready", return_value=True),
        patch.object(ui.playback_handler, "_apply_adaptive_manifest", side_effect=apply),
    ):
        ui.play_video(episode_data=MOCK_EPISODE_DATA)

    assert seen["software_widevine_cap"] is False
    assert seen["force_isa"] is True
    assert seen["manifest_type"] == "mpd"
