# Project Context (`CONTEXT.md`)

Running state of the project: what it is, how it currently works, and what changed recently. See [AGENTS.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/AGENTS.md) for constraints and [NOTES.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/NOTES.md) for root-cause research.

## What this is
`teams-pwa-companion` ([teams_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/teams_pwa_companion.py)) is a user-level systemd daemon for Kubuntu 26.04 / KDE Plasma 6 Wayland. It adds a tray icon with unread badge, a taskbar badge (`com.canonical.Unity.LauncherEntry`), click-to-focus, and call/meeting/message sounds and alerts for the Microsoft Teams **Chrome PWA** (app id `ompifgpmddkgmclendfeacglnodjjndh`).

## Glossary
- **PWA window**: the Chrome app window for Teams (KWin resource class `chrome-ompifgpmddkgmclendfeacglnodjjndh-Default`).
- **KWin match id**: handle returned by `org.kde.krunner1.Match`, used with `Run` to focus the window.
- **AT-SPI title**: the page title exposed on the accessibility bus; the only place the `(N)` unread prefix is visible on Chrome 157+.
- **Launcher badge**: the number on the KDE taskbar icon, driven by `UnityLauncherBridge.set_badge`.

## Data flow for the unread count
1. `poll_kwin_window()` runs on a timer and calls `_find_teams_window()`.
2. KWin `Match("Microsoft Teams")` gives the window and its match id.
3. If the KWin caption has no `(N)`, `_atspi_teams_title()` supplies the real page title.
4. `UNREAD_RE` extracts N; on change, the tray icon, tooltip and launcher badge are updated.
5. `_trigger_persistent_meeting_alert()` raises an urgent badge with the *real* count (no forcing to 1).

## Recent changes
- **2026-12-01 — Fixed tray count missing and taskbar badge stuck at "1"** (branch `fix-unread-badge-count`, pushed to `armandjordaan/teams-pwa-companion`):
  - Cause 1: Chrome 157 window captions no longer include the page title -> count always parsed as 0. Fix: AT-SPI title fallback + anchored `UNREAD_RE`.
  - Cause 2: alert path set the launcher badge to `max(1, count)` and the poll loop only republishes on change -> stale `1`. Fix: publish the real count.
  - Details in NOTES.md, Investigation 3.

## Open items
- The `(N)` case via AT-SPI has not been observed live (no unread messages at test time). Confirm on the next real unread message that both the tray and taskbar show the count.
- Branch `fix-unread-badge-count` has not been merged to `main`; no PR opened yet.
- `gh` active account was switched to `armandjordaan` to push; switch back with `gh auth switch --user armandjordaan-inovo` if the work account is wanted by default.
- The AT-SPI walk is synchronous on the Qt main thread; if Chrome hangs it could stall the poll.

## Environment
Kubuntu 26.04, KDE Plasma 6.6.6 (`kwin_wayland`), PipeWire 1.6.2, Google Chrome 157.0.8103.78. System `/usr/bin/python3` with `PyQt6`, `dbus-python`, `PyGObject`; no PyPI packages.
