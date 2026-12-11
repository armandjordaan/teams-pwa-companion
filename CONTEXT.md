# Project Context (`CONTEXT.md`)

Running state of the project: what it is, how it currently works, and what changed recently. See [AGENTS.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/AGENTS.md) for constraints and [NOTES.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/NOTES.md) for root-cause research.

## What this is
A suite of user-level systemd daemons for Kubuntu 26.04 / KDE Plasma 6 Wayland (with X11/Hyprland/Sway/GNOME fallbacks) that add live system tray icons with unread badges, native taskbar badges (`com.canonical.Unity.LauncherEntry`), click-to-focus, and dual speaker/headphone PipeWire alerts for Google Chrome PWAs:
- **Teams**: [teams_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/teams_pwa_companion.py) (app id `ompifgpmddkgmclendfeacglnodjjndh`)
- **Outlook**: [outlook_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook_pwa_companion.py) (app id `faolnafnngnfdaknnbpnkhgohbobgegn`) + optional [outlook-badge-extension/](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook-badge-extension/manifest.json)
- **WhatsApp Web**: [whatsapp_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp_pwa_companion.py) (app id `hnpfjngllnobngcgfapefoaidbinmjnm`) + optional [whatsapp-badge-extension/](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp-badge-extension/manifest.json)

## Glossary
- **PWA window**: the Chrome app window for Teams (`chrome-ompifgpmddkgmclendfeacglnodjjndh-Default`), Outlook (`chrome-faolnafnngnfdaknnbpnkhgohbobgegn-Default`), or WhatsApp (`chrome-hnpfjngllnobngcgfapefoaidbinmjnm-Default`).
- **KWin match id**: handle returned by `org.kde.krunner1.Match`, used with `Run` to focus the window.
- **AT-SPI title**: the page title exposed on the accessibility bus; the only place the `(N)` unread prefix is visible on Chrome 157+.
- **Launcher badge**: the number on the KDE taskbar icon, driven by `UnityLauncherBridge.set_badge`.

## Data flow for the unread count
1. `poll_kwin_window()` runs on a 1-second timer and locates the PWA window via KWin (or desktop fallback).
2. If the KWin caption has no `(N)`, AT-SPI supplies the real page title (stripping Chrome audio/memory suffixes).
3. For Outlook and WhatsApp, the optional unpacked Chrome MV3 extensions mirror the live DOM unread count into `document.title` as `(N) ...` (falling back to `navigator.setAppBadge` only when the DOM view is unmounted):
   - Outlook reads the Inbox folder unread counter.
   - WhatsApp sums per-chat unread message badges in `#pane-side`, using the left-rail Chats badge (unread chat count) as a floor when unread chats are scrolled out of view.
   Without the extensions, incoming D-Bus desktop notifications increment a fallback counter.
4. Anchored regexes extract `N`; on change, the tray icon, tooltip, and launcher badge are updated without ever forcing `max(1, count)`.

## Recent changes
- **2026-12-11 — Added per-app notification logs**: `~/.local/state/pwa-companions/{teams,outlook,whatsapp}-notifications.log`, JSON lines, rotated daily at midnight, gzipped, 30-day retention, mode `0600`. Details in [AGENTS.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/AGENTS.md#notification-logs).
- **2026-12-01 — Fixed Teams tray count missing and taskbar badge stuck at "1"**:
  - Cause 1: Chrome 157 window captions no longer include the page title -> count always parsed as 0. Fix: AT-SPI title fallback + anchored unread regex.
  - Cause 2: alert path set the launcher badge to `max(1, count)` and the poll loop only republishes on change -> stale `1`. Fix: publish the real count.
- **2026-12-02 — Added Outlook & WhatsApp PWA companions, Chrome badge extensions, and multi-daemon fixes** (PR #1 merged to `main`):
  - Added [outlook_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook_pwa_companion.py), [whatsapp_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp_pwa_companion.py), [outlook-badge-extension/](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook-badge-extension/manifest.json), and [whatsapp-badge-extension/](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp-badge-extension/manifest.json).
  - Updated [install.sh](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/install.sh) to support `./install.sh [all|teams|outlook|whatsapp]` (default `all`).
  - Hardened D-Bus eavesdropping (`HANDLER_RESULT_HANDLED` on eavesdropped calls to prevent `UnknownMethod` replies, metadata-only origin matching, shared `x-pwa-companion` exclusion), PipeWire cross-app audio detection, anchored regexes, and clear-badge / window-open baselines.
- **2026-12-02 — Fixed WhatsApp badge extension to count total unread messages instead of unread chats**:
  - Updated [whatsapp-badge-extension/content.js](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp-badge-extension/content.js) to sum `#pane-side` per-chat unread message badges (`Math.max(paneCount, navCount)`) and keep the exact `(${currentCount}) ` title prefix protected from WhatsApp's native chat-count overwrites. Verified live `(N)` AT-SPI counts across Teams, Outlook, and WhatsApp.

## Open items
- The AT-SPI walk is synchronous on the Qt main thread; if Chrome hangs it could stall the 1-second poll.

## Environment
Kubuntu 26.04, KDE Plasma 6.6.6 (`kwin_wayland`), PipeWire 1.6.2, Google Chrome 157.0.8103.78. System `/usr/bin/python3` with `PyQt6`, `dbus-python`, `PyGObject`; no PyPI packages.
