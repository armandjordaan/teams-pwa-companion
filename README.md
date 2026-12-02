# Chrome PWA Companions for KDE Plasma (`teams-pwa-companion`)

Lightweight Python/PyQt6 companion daemons for **Kubuntu 26.04 (KDE Plasma 6 Wayland)** — with fallbacks for X11, Hyprland, Sway, and GNOME — that restore native desktop app integration (System Tray unread badges, KDE Taskbar icon badges, click-to-focus across multi-monitor setups, and dual speaker/headphone audio alerts) for Google Chrome PWAs:

- **Microsoft Teams PWA** ([teams_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/teams_pwa_companion.py))
- **Microsoft Outlook PWA** ([outlook_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook_pwa_companion.py))
- **WhatsApp Web PWA** ([whatsapp_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp_pwa_companion.py))

---

## Why This Exists

Running Microsoft Teams, Outlook, and WhatsApp Web as Google Chrome Progressive Web Apps (PWAs) provides reliable PipeWire/XDG Desktop Portal screen sharing on KDE Plasma Wayland (unlike the `teams-for-linux` Snap package, see [NOTES.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/NOTES.md)). However, Chrome PWAs on Linux suffer from three desktop integration gaps:

1. **No System Tray Icon (`StatusNotifierItem`)**: Web apps cannot create a persistent KDE System Tray icon or display an unread badge in the tray.
2. **No KDE Taskbar Unread Badge**: Google Chrome on Linux does not implement the `com.canonical.Unity.LauncherEntry` D-Bus protocol for `navigator.setAppBadge()`, so KDE's Icons-Only Task Manager never shows unread counts on PWA icons.
3. **Missed Call, Meeting, Email & Message Alerts**:
   - On multi-monitor setups, PWAs often suppress notifications or play audio only to an idle headset when the window is open on another monitor.
   - KDE's notification daemon (`kded6`) rate-limits burst notifications from Chrome and expires normal popups after 10 seconds.

---

## Features

- **Live KDE System Tray Icons with Unread Badges**:
  - Locates each PWA window via KWin's Wayland D-Bus interface (`org.kde.KWin /WindowsRunner`) and reads its live page title from the AT-SPI accessibility bus (Chrome 157+ no longer puts the page title in the KWin caption), rendering a red unread count badge on each tray icon.
  - **Left-click** any tray icon to focus/raise its PWA window across all monitors (or launch it if closed).
- **Native KDE Taskbar Unread Badges (`com.canonical.Unity.LauncherEntry`)**:
  - Publishes native unread counts to KDE's Icons-Only Task Manager for Teams, Outlook, and WhatsApp PWA desktop entries.
- **Distinct Dual Speaker + Headphone Audio Alerts**:
  - Plays alerts simultaneously through laptop speakers and USB headphones (`pw-play --target=<sink>` across all active PipeWire output sinks, toggleable per tray icon):
    - **Teams**: Telephone ringtone on incoming calls (with auto-focus + persistent critical popup), melodic chime on meeting starts, short blip on chat messages.
    - **Outlook**: Crisp email chime on new emails, distinct calendar chime on reminders, plus right-click `New Email` / `Open Calendar` shortcuts.
    - **WhatsApp**: Distinct instant-message chime on new messages, ringtone + optional auto-focus on incoming calls.
- **Optional Unpacked Chrome Badge Helper Extensions (Outlook & WhatsApp)**:
  - Because Outlook on the web and WhatsApp Web (in Chrome 157 PWA mode) do not put `(N)` in `document.title` natively, [outlook-badge-extension/](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook-badge-extension/manifest.json) and [whatsapp-badge-extension/](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp-badge-extension/manifest.json) mirror the live DOM unread count (with `navigator.setAppBadge` fallback) straight into `document.title` so both tray and taskbar badges stay synced up and down.

---

## Files in This Repository

| File | Description |
| :--- | :--- |
| [teams_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/teams_pwa_companion.py) | Microsoft Teams Chrome PWA companion daemon. |
| [outlook_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook_pwa_companion.py) | Microsoft Outlook Chrome PWA companion daemon. |
| [whatsapp_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp_pwa_companion.py) | WhatsApp Web Chrome PWA companion daemon. |
| [outlook-badge-extension/](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook-badge-extension/manifest.json) | Optional MV3 Chrome extension that mirrors Outlook's Inbox unread count into `document.title`. |
| [whatsapp-badge-extension/](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp-badge-extension/manifest.json) | Optional MV3 Chrome extension that mirrors WhatsApp Web's unread count into `document.title`. |
| [install.sh](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/install.sh) | Installer script that configures and enables `systemd --user` services (`./install.sh [all\|teams\|outlook\|whatsapp]`). |
| [NOTES.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/NOTES.md) | Deep-dive root cause analysis of `teams-for-linux` Snap screen-sharing failures and Chrome PWA notification architecture on Kubuntu 26.04. |
| [AGENTS.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/AGENTS.md) | Instructions and technical context for AI coding agents. |
| [CONTEXT.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/CONTEXT.md) | Running project context: current state, recent changes, and open items. |
| [GEMINI.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/GEMINI.md) | Gemini / Antigravity agent guidelines for this repository. |
| [CLAUDE.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/CLAUDE.md) | Claude Code agent guidelines for this repository. |
| [LICENSE](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/LICENSE) | MIT License. |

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

This creates the corresponding `~/.config/systemd/user/{teams,outlook,whatsapp}-pwa-companion.service` units ordered after `plasma-plasmashell.service` so the KDE system tray is ready on boot, enables them, and starts/restarts them immediately.

### Optional: Load the Outlook & WhatsApp Chrome Unread Badge Extensions

1. Open `chrome://extensions` in Google Chrome.
2. Enable **Developer mode** (top-right).
3. Click **Load unpacked** and select [outlook-badge-extension](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook-badge-extension) and/or [whatsapp-badge-extension](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp-badge-extension).
4. Reload the Outlook / WhatsApp PWA windows (`Ctrl+R`).

### Useful Commands

```bash
# Check service status
systemctl --user status teams-pwa-companion.service outlook-pwa-companion.service whatsapp-pwa-companion.service

# View live logs
journalctl --user -u teams-pwa-companion.service -u outlook-pwa-companion.service -u whatsapp-pwa-companion.service -f

# Restart a companion daemon
systemctl --user restart teams-pwa-companion.service

# Stop and disable auto-start
systemctl --user disable --now teams-pwa-companion.service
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

- **Tray shows no count / taskbar badge wrong**: check that AT-SPI sees the PWA windows:
  ```bash
  python3 -I -c "import gi; gi.require_version('Atspi','2.0'); from gi.repository import Atspi as A; d=A.get_desktop(0); [print(repr(w.get_name())) for i in range(d.get_child_count()) for a in [d.get_child_at_index(i)] if a and 'chrome' in (a.get_name() or '').lower() for w in [a.get_child_at_index(j) for j in range(a.get_child_count())] if w]"
  ```
  The Teams window should read `(N) Chat | ... | Microsoft Teams` when unread; Outlook and WhatsApp should include `(N)` once their badge extensions are loaded. Restart services afterwards if needed.

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/LICENSE) file for details.
