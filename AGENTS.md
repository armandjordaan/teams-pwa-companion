# Agent Guidelines (`AGENTS.md`)

## Project Purpose
This repository provides lightweight KDE Plasma 6 Wayland background daemons (with X11/Hyprland/Sway/GNOME fallbacks) that add live System Tray icons with unread badge counts, native KDE Taskbar launcher badges (`com.canonical.Unity.LauncherEntry`), click-to-focus support via KWin D-Bus, and dual-output (laptop speakers + headphones) PipeWire audio alerts for Google Chrome PWAs on Kubuntu 26.04:
- **Microsoft Teams PWA**: [teams_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/teams_pwa_companion.py)
- **Microsoft Outlook PWA**: [outlook_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook_pwa_companion.py) (+ optional [outlook-badge-extension/](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook-badge-extension/manifest.json))
- **WhatsApp Web PWA**: [whatsapp_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp_pwa_companion.py) (+ optional [whatsapp-badge-extension/](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp-badge-extension/manifest.json))

## Key Files
- [teams_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/teams_pwa_companion.py): Single-file Python 3 daemon for Microsoft Teams PWA (call ringtone, meeting chime, message blip, auto-focus).
- [outlook_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook_pwa_companion.py): Single-file Python 3 daemon for Microsoft Outlook PWA (unread badge, email/reminder chimes, quick actions).
- [whatsapp_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp_pwa_companion.py): Single-file Python 3 daemon for WhatsApp Web PWA (unread badge, message/call chimes, call auto-focus).
- [outlook-badge-extension/](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook-badge-extension/manifest.json) & [whatsapp-badge-extension/](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp-badge-extension/manifest.json): Unpacked Chrome MV3 extensions (`"world": "MAIN"`) that mirror live DOM unread counts into `document.title` for Chrome 157+ AT-SPI reading (Inbox unread count for Outlook; sum of `#pane-side` unread message badges with left-rail unread-chat floor for WhatsApp; `setAppBadge` fallback only when DOM is unmounted).
- [install.sh](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/install.sh): Generates and enables `~/.config/systemd/user/{teams,outlook,whatsapp}-pwa-companion.service` (`./install.sh [all|teams|outlook|whatsapp]`, default `all`).
- [README.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/README.md): User documentation, installation steps, and recommended Chrome/PWA settings.
- [CONTEXT.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/CONTEXT.md): Current state, recent changes, and open items.
- [NOTES.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/NOTES.md): Deep technical root-cause notes on `teams-for-linux` Snap screen-sharing failures and Chrome PWA D-Bus/notification limitations.

## Architecture & Constraints
1. **No External Pip Dependencies Required**:
   - Always use `/usr/bin/python3` with system-installed packages (`python3-pyqt6`, `python3-dbus`, `python3-gi`). Do not require a virtual environment unless explicitly requested, as the systemd user services execute `/usr/bin/python3` directly.
2. **Wayland Window Detection & Activation**:
   - On KDE Plasma 6 Wayland, X11 tools like `wmctrl` or `xdotool` cannot see native Wayland windows or reliably inspect all KWin surfaces.
   - Use KWin's D-Bus KRunner interface (`org.kde.KWin`, path `/WindowsRunner`, interface `org.kde.krunner1`) to locate and activate PWA windows (`Run(match_id, "")`).
3. **Unread Count Source (Chrome 157+)**:
   - KWin window captions are only `Microsoft Teams (PWA)`, `Outlook (PWA)`, and `WhatsApp Web`, and **never contain the `(N)` unread count**. Read the page title from AT-SPI (`gi.repository.Atspi`, Chrome application windows without the `Google Chrome` suffix, stripping Chrome's `– Audio playing` / `- High memory usage` suffixes).
   - Keep unread regexes anchored to the start of the title (with only the optional legacy KWin app prefix) so chat names or email subjects containing `(2)` never match.
   - Never force the launcher badge to a non-real value (e.g. `max(1, count)`): the poll loop only republishes on change, so a forced value stays stale. Always publish the real `last_unread_count`.
4. **D-Bus Eavesdropping & Cross-Daemon Isolation**:
   - Return `dbus.lowlevel.HANDLER_RESULT_HANDLED` for eavesdropped `org.freedesktop.Notifications.Notify` `method_call` copies (`message.get_destination() != self.bus.get_unique_name()`) so `libdbus` never bounces `UnknownMethod` back to callers.
   - Match notification origins strictly on metadata (`x-kde-origin-name`, `desktop-entry`, `app_name`), never `summary`/`body`, and tag companion notifications with `"x-pwa-companion": True`.
5. **Chrome PWA Identifiers**:
   - **Teams**: App ID `ompifgpmddkgmclendfeacglnodjjndh` -> `application://chrome-ompifgpmddkgmclendfeacglnodjjndh-Default.desktop` (`/com/canonical/unity/launcherentry/teams_pwa`)
   - **Outlook**: App ID `faolnafnngnfdaknnbpnkhgohbobgegn` -> `application://chrome-faolnafnngnfdaknnbpnkhgohbobgegn-Default.desktop` (`/com/canonical/unity/launcherentry/outlook_pwa`)
   - **WhatsApp**: App ID `hnpfjngllnobngcgfapefoaidbinmjnm` -> `application://chrome-hnpfjngllnobngcgfapefoaidbinmjnm-Default.desktop` (`/com/canonical/unity/launcherentry/whatsapp_pwa`)

## Verification & Testing
After modifying any daemon script or [install.sh](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/install.sh):
1. Restart the affected user service(s):
   ```bash
   systemctl --user restart teams-pwa-companion.service outlook-pwa-companion.service whatsapp-pwa-companion.service
   systemctl --user status teams-pwa-companion.service outlook-pwa-companion.service whatsapp-pwa-companion.service --no-pager
   ```
2. Verify registration with KDE's `StatusNotifierWatcher`:
   ```bash
   qdbus6 org.kde.StatusNotifierWatcher /StatusNotifierWatcher org.kde.StatusNotifierWatcher.RegisteredStatusNotifierItems
   ```
3. Check logs for D-Bus or Qt warnings:
   ```bash
   journalctl --user -u teams-pwa-companion.service -u outlook-pwa-companion.service -u whatsapp-pwa-companion.service -n 50 --no-pager
   ```

## Notification Logs
- Each companion logs only the desktop notifications that matched its own app (so no duplicates across daemons) to `${XDG_STATE_HOME:-~/.local/state}/pwa-companions/{teams,outlook,whatsapp}-notifications.log`.
- Format: one JSON object per line (`ts`, `app`, `origin`, `desktop_entry`, `summary`, `body`, `kind`). Outlook and WhatsApp log after their existing 3-second duplicate check, so an identical repeat within 3s is not logged; Teams has no such check and logs every matched notification.
- Rotation: `TimedRotatingFileHandler` at local midnight, triggered by the first write after midnight (a day with no notifications creates no archive). Archives are gzipped as `<log>.YYYY-MM-DD.gz`, named after the day the messages arrived.
- Retention: the newest 30 archives are kept, and archives whose filename date is more than 30 days old are deleted (judged by filename date, not mtime). This runs at startup, after each rotation and hourly (`maintain_notification_log`, driven by a `QTimer` in `main()`); the hourly pass also archives a live log that has been idle for more than 30 days so old message text never lingers in it.
- Crash safety: rotation moves the live log to `<archive>.gz.pending`, compresses it to `.gz.tmp` and renames it into place. Leftover `.pending` files are finished and `.tmp` files deleted at startup / next rotation.
- Files are `0600` and the directory `0700` because bodies contain message text.
- The helper block (`log_notification` and friends) is duplicated in each script by design (no shared module to install); it never raises, so a log failure cannot break a daemon. Notifications from the companions themselves are not logged.
