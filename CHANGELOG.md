# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [0.13.0] - 2026-11-28
- Show the Discover list from Angel's watch home.

## [0.12.0] - 2026-11-28
- Skip or allow categories for this Angel account from Settings or while a video is playing.

## [0.11.1] - 2026-11-20
- Add Kodi checks and a test inventory for each shipped feature.

## [0.11.0] - 2026-11-15
- Watch a Guild torch, vote, and replay a finished one.

## [0.10.0] - 2026-11-11
- Show the signed-in watchlist and add or remove movies, series, and specials.

## [0.9.0] - 2026-11-11
- Play closed captions from the Angel stream.

## [0.8.0] - 2026-11-10
- Show the watch-page title tags on movies, series, and specials.

## [0.7.0] - 2026-11-10
- Revoke the Angel session on logout

## [0.6.1] - 2026-11-10
- Recognize the resolved stream as this episode.

## [0.6.0] - 2026-11-09
- Send watch progress to Angel during playback and resume catalog titles from that position.
- Clear Kodi's stored stop so resume stays on Angel's position.
- A title with no saved position starts at the beginning. A failed read keeps the cached time.

## [0.5.9] - 2026-11-08
- Stop requesting `primaryFlowPhases`. Angel's phase-manager service is refusing connections, and that error was hiding the seasons.

## [0.5.8] - 2026-11-02
- Add the setting Log authentication steps. It is off by default.
- Turning it on warns that kodi.log can include the Angel email and a one-time login code.

## [0.5.7] - 2026-11-01
- Require `script.module.auth0-ciam-client` 0.0.5.
- Test dependency is `auth0-ciam-client` tag `v0.2.2`.

## [0.5.6] - 2026-02-04
- Build system and CI/CD improvements, code quality enhancements, and documentation updates

## [0.5.5] - 2026-02-02
- Refactor CI workflows to eliminate ZIP building duplication and improve efficiency

## [0.5.4] - 2026-02-02
- Add multi-version Python testing (3.9-3.12) for forward compatibility and make addon checker warnings non-blocking

## [0.5.3] - 2026-02-02
- Update kodi-addon-builder to v0.3.7 and fix CI test path for Python 3.9 compatibility validation

## [0.5.2] - 2026-02-02
- Release version 0.5.2

## [0.5.1] - 2026-02-01
- Release version 0.5.1

## [0.5.0] - 2026-02-01
- Release version 0.5.0

## [0.4.1] - 2026-01-07
- bugfix: erroneous attempt to set duration on unavailable episodes resulted in episode_menu errors.  updated duration logic to be gated by episode availability.
- [Bug-fix] Handle unavailable episodes (source: None) without crashing

## [0.4.0] - 2026-01-07
- Major refactor, menu building, debug and trace settings, etc.
- Feat: Enhanced Kodi UI, streaming, debugging, and API tracing
- i18n: reorganize strings.po into logical sections and update settings.xml references; replace hardcoded labels with IDs/core strings; add missing entries

## [0.3.1] - 2026-01-02
- Fix unplayable ListItems.  Slight refactor of item creation for consistency.
- Refactor: ListItem creation in KodiUIInterface to improve episode handling and playback properties.  FIX: Fix unplayable items

## [0.3.0] - 2026-01-02
- Unit Test coverage at 100%.  Small tweaks to code as unit tests uncovered minor issues.
- FEATURE: start testing framework.  break out unit test structure.  refactor quite a bit of kodi_ui_interface.py as testing uncovered old code and redundant processing.

## [0.2.2] - 2025-12-23
- remove unecessary file operation

## [0.2.1] - 2025-12-23
- fixing simplecache install issues

## [0.2.0] - 2025-12-23
- Fix episode handling for unavailable episodes
- Updated Episode parser to handle unavailable episodes Other cleanup items

## [0.1.4] - 2025-12-23
- testing tag-based workflow

## [0.1.3] - 2025-12-23
- testing tag-based build process

## [0.1.2] - 2025-12-23
- Release patch for 0.1.2
- Renaming ZIP file to no longer prepend "kodi" to the front.

## [0.1.1-test] - 2025-12-23
- update build process to have correct name and version in teh zipfile name

## [0.1.0-test] - 2025-12-23
- Update addon.xml to test tagging triggers
- REFACTOR: iterating on the new workflow.
- REFACTOR - step 1, moving files to new subdirectories and working on .gitattributes for a easy ZIP process
- Update .gitignore to exclude .pkl files and modify symlink command in BUILD.md
- Remove unused binary files: new_dev_shell_angel_session.pkl and temp.pickle
- Update BUILD.md to enhance development instructions and clarify release workflow
- Fix regex for release branch detection in zip file naming
- Refactor GitHub Actions workflow to ensure conditional steps for main and release branches
- Refactor GitHub Actions workflow to use softprops/action-gh-release for creating releases and uploading assets