# Chrome PWA Companions for KDE Plasma (`teams-pwa-companion`)

Lightweight Python/PyQt6 companion daemons for **Kubuntu 26.04 (KDE Plasma 6 Wayland)** — with fallbacks for X11, Hyprland, Sway, and GNOME — that restore native desktop app integration (System Tray unread badges, KDE Taskbar icon badges, click-to-focus across multi-monitor setups, and dual speaker/headphone audio alerts) for Google Chrome PWAs:

- **Microsoft Teams PWA** ([teams_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/teams_pwa_companion.py))
- **Microsoft Outlook PWA** ([outlook_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook_pwa_companion.py))
- **WhatsApp Web PWA** ([whatsapp_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp_pwa_companion.py))

---

## Why This Exists

Running Microsoft Teams, Outlook, and WhatsApp Web as Google Chrome Progressive Web Apps (PWAs) provides reliable PipeWire/XDG Desktop Portal screen sharing on KDE Plasma Wayland (unlike the `teams-for-linux` Snap package; see [NOTES.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/NOTES.md)). However, Chrome PWAs on Linux suffer from three desktop integration gaps:

1. **No System Tray Icon (`StatusNotifierItem`)**: Web apps cannot create a persistent KDE System Tray icon or display an unread badge in the tray.
2. **No KDE Taskbar Unread Badge**: Google Chrome on Linux does not implement the `com.canonical.Unity.LauncherEntry` D-Bus protocol for `navigator.setAppBadge()`, so KDE's Icons-Only Task Manager never shows unread counts on PWA icons.
3. **Missed Call, Meeting, Email & Message Alerts**:
   - On multi-monitor setups, PWAs often suppress notifications or play audio only to an idle headset when the window is open on another monitor.
   - KDE's notification daemon (`kded6`) rate-limits burst notifications from Chrome and expires normal popups after 10 seconds.

---

## Features

- **Live KDE System Tray Icons with Unread Badges**:
  - Locates each PWA window via KWin's Wayland D-Bus interface (`org.kde.KWin /WindowsRunner`) and reads its live page title from the AT-SPI accessibility bus (Chrome 157+ no longer includes page titles in Wayland window captions), rendering a high-contrast red unread badge directly on each tray icon.
  - **Left-click** any tray icon to immediately focus/raise its PWA window across all monitors (or launch it if closed).
  - **Right-click** context menu to inspect unread status, toggle dual speaker+headphone output, toggle auto-focus (Teams/WhatsApp), use Outlook quick actions (`New Email`, `Open Calendar`), clear the displayed badge, or trigger individual test alerts.
- **Native KDE Taskbar Unread Badges (`com.canonical.Unity.LauncherEntry`)**:
  - Publishes real unread counts to KDE's Icons-Only Task Manager for Teams, Outlook, and WhatsApp PWA desktop entries without ever sticking at a stale `1`.
- **Distinct Dual Speaker + Headphone PipeWire Audio Alerts**:
  - Plays alerts simultaneously through laptop speakers and USB headphones (`pw-play --target=<sink>` across all active `alsa_output.*` sinks, toggleable per tray icon):

  | Companion | Event | Sound (`/usr/share/sounds/freedesktop/stereo/`) | Extra Action |
  | :--- | :--- | :--- | :--- |
  | **Teams** | Incoming call | `phone-incoming-call.oga` | Critical persistent popup + auto-focus |
  | **Teams** | Meeting started | `service-login.oga` | Critical persistent popup + auto-focus |
  | **Teams** | Chat message | `dialog-information.oga` | Short blip (no focus jump) |
  | **Outlook** | New email | `message.oga` | Audible chime (no focus jump) |
  | **Outlook** | Calendar reminder | `complete.oga` | Urgent taskbar flag |
  | **WhatsApp** | New message | `message-new-instant.oga` | Audible chime (no focus jump) |
  | **WhatsApp** | Incoming call | `phone-incoming-call.oga` | Urgent taskbar flag + optional auto-focus |

- **Optional Unpacked Chrome Badge Helper Extensions (Outlook & WhatsApp)**:
  - Outlook on the web never puts `(N)` in `document.title` natively, and WhatsApp Web's native title/Chats rail only counts unread *conversations* (or stays `web.whatsapp.com` on Chrome 157 PWAs) rather than total unread *messages*.
  - [outlook-badge-extension/](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook-badge-extension/manifest.json) mirrors Outlook's live Inbox unread count into `document.title`.
  - [whatsapp-badge-extension/](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp-badge-extension/manifest.json) sums per-chat unread message badges in `#pane-side` (with the left-rail Chats count as a floor when unread chats are scrolled out of view) and mirrors the total unread message count into `document.title`.
  - Without the extensions, Outlook and WhatsApp companions still chime on incoming Chrome desktop notifications and track a fallback arrival count that clears when you focus the app.

---

## Files in This Repository

| File | Description |
| :--- | :--- |
| [teams_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/teams_pwa_companion.py) | Microsoft Teams Chrome PWA companion daemon (call/meeting/message alerts, IndexedDB meeting-start tailing, PipeWire call detection). |
| [outlook_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook_pwa_companion.py) | Microsoft Outlook Chrome PWA companion daemon (unread badge, email/reminder chimes, `New Email` / `Open Calendar` shortcuts). |
| [whatsapp_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp_pwa_companion.py) | WhatsApp Web Chrome PWA companion daemon (unread badge, message/call chimes, optional call auto-focus). |
| [outlook-badge-extension/](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook-badge-extension/manifest.json) | Optional MV3 Chrome extension that mirrors Outlook's Inbox unread count into `document.title`. |
| [whatsapp-badge-extension/](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp-badge-extension/manifest.json) | Optional MV3 Chrome extension that sums WhatsApp Web's unread message badges into `document.title`. |
| [install.sh](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/install.sh) | Installer script that configures and enables `systemd --user` services (`./install.sh [all\|teams\|outlook\|whatsapp]`). |
| [NOTES.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/NOTES.md) | Deep-dive root cause analysis of `teams-for-linux` Snap screen-sharing failures, Chrome 157 AT-SPI behavior, and multi-daemon D-Bus architecture. |
| [AGENTS.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/AGENTS.md) | Instructions and technical constraints for AI coding agents. |
| [CONTEXT.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/CONTEXT.md) | Running project context: current state, recent changes, and open items. |
| [GEMINI.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/GEMINI.md) | Gemini / Antigravity agent guidelines for this repository. |
| [CLAUDE.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/CLAUDE.md) | Claude Code agent guidelines for this repository. |
| [LICENSE](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/LICENSE) | MIT License. |

---

## Requirements

System Python 3 packages (no `pip` or virtual environment required):

```bash
sudo apt install python3-pyqt6 python3-dbus python3-gi gir1.2-atspi-2.0
```

---

## Installation & Service Management

### Install / Update the Auto-Start Services

```bash
# Install and enable all three companions (Teams, Outlook, WhatsApp)
./install.sh

# Or install an individual companion
./install.sh teams
./install.sh outlook
./install.sh whatsapp
```

This creates `~/.config/systemd/user/{teams,outlook,whatsapp}-pwa-companion.service` ordered after `plasma-plasmashell.service` so the KDE system tray is ready on boot, enables them, and starts/restarts them immediately.

### Optional: Load the Outlook & WhatsApp Chrome Unread Badge Extensions

1. Open `chrome://extensions` in Google Chrome.
2. Enable **Developer mode** (top-right).
3. Click **Load unpacked** and select [outlook-badge-extension](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook-badge-extension) and/or [whatsapp-badge-extension](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp-badge-extension).
4. Reload the Outlook / WhatsApp PWA windows (`Ctrl+R`).
5. Whenever you pull updates to an extension's `content.js`, click **↻ Reload** on its card in `chrome://extensions` and press **`Ctrl+R`** in the PWA window.

### Useful Commands

```bash
# Check service status
systemctl --user status teams-pwa-companion.service outlook-pwa-companion.service whatsapp-pwa-companion.service --no-pager

# View live logs for all three daemons
journalctl --user -u teams-pwa-companion.service -u outlook-pwa-companion.service -u whatsapp-pwa-companion.service -f

# Notification history (one JSON line per notification; rotated daily, gzipped, kept 30 days; a day with no notifications has no archive)
tail -f ~/.local/state/pwa-companions/{teams,outlook,whatsapp}-notifications.log
zcat ~/.local/state/pwa-companions/whatsapp-notifications.log.2026-12-10.gz   # an archived day

# Restart a companion daemon
systemctl --user restart whatsapp-pwa-companion.service

# Stop and disable auto-start
systemctl --user disable --now whatsapp-pwa-companion.service
```

---

## Recommended Chrome & PWA Settings

1. **Prevent Chrome Memory Saver from Suspending Your PWAs**:
   - Open `chrome://settings/performance` in Google Chrome.
   - Under **Memory -> Always keep these sites active**, add:
     - `teams.cloud.microsoft`
     - `teams.microsoft.com`
     - `outlook.office.com`
     - `outlook.cloud.microsoft`
     - `web.whatsapp.com`
2. **Enable Teams Meeting-Start Banners**:
   - In the Teams PWA, open **`...` (Settings and more) -> Settings -> Notifications and activity**.
   - Enable **Play sounds for incoming calls and notifications** and set **Meeting started notification** to **Banner and feed**.
3. **Enable Outlook Desktop Notifications**:
   - In the Outlook PWA, open **Settings -> General -> Notifications -> Desktop notifications** and allow notifications in Chrome.

---

## Troubleshooting

- **Tray shows no count / taskbar badge wrong**: inspect the live AT-SPI titles Chrome exposes:
  ```bash
  python3 -I -c "import gi; gi.require_version('Atspi','2.0'); from gi.repository import Atspi as A; d=A.get_desktop(0); [print(repr(w.get_name())) for i in range(d.get_child_count()) for a in [d.get_child_at_index(i)] if a and 'chrome' in (a.get_name() or '').lower() for w in [a.get_child_at_index(j) for j in range(a.get_child_count())] if w]"
  ```
  Expected titles when unread items exist:
  - Teams: `(N) Chat | ... | Microsoft Teams`
  - Outlook (with extension): `(N) Inbox - ... - Outlook`
  - WhatsApp (with extension): `(N) WhatsApp`
- **Debug Chrome badge extensions**: open DevTools (`F12`) inside the Outlook or WhatsApp PWA and run `__outlookBadgeDebug()` or `__whatsappBadgeDebug()` in the Console to inspect the live DOM vs. `setAppBadge` counts.

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/LICENSE) file for details.
