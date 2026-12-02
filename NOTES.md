# Technical Research & Root Cause Notes (`NOTES.md`)

## System Environment
- **OS**: Kubuntu 26.04 (Resolute)
- **Desktop Environment**: KDE Plasma 6.6.6 (`kwin_wayland`, 3 connected displays)
- **Portals**: `xdg-desktop-portal 1.20.3`, `xdg-desktop-portal-kde 6.6.6`
- **PipeWire**: `1.6.2` (`/run/user/1000/pipewire-0` and `/run/user/1000/pipewire-0-manager`)
- **Browser**: `google-chrome-stable 157.0.8103.78`
- **Installed Chrome PWA IDs**:
  - **Microsoft Teams**: `ompifgpmddkgmclendfeacglnodjjndh` (`https://teams.cloud.microsoft/`)
  - **Microsoft Outlook**: `faolnafnngnfdaknnbpnkhgohbobgegn` (`https://outlook.office.com/`)
  - **WhatsApp Web**: `hnpfjngllnobngcgfapefoaidbinmjnm` (`https://web.whatsapp.com/`)

---

## Investigation 1: Why `teams-for-linux` (Snap `v2.29.0`, rev `2718`) Failed to Share Screen

### Root Cause 1: Electron `desktopCapturer.getSources({ types: ['window', 'screen'] })` Deadlock on KDE Portal
In `/snap/teams-for-linux/2718/resources/app.asar`, `teams-for-linux` injects a preload script that calls:
```js
desktopCapturer.getSources({ types: ['window', 'screen'] })
```
Under Chromium/Electron's Wayland PipeWire capturer (`WebRTCPipeWireCapturer`), passing both `window` and `screen` causes Chromium to initiate **two sequential/competing `org.freedesktop.portal.ScreenCast` sessions** before the user even picks a source in the WebRTC UI. On KDE Plasma (`xdg-desktop-portal-kde`), this causes duplicate portal dialogs or an aborted PipeWire stream before `getUserMedia` completes.

*(Note: Upstream `teams-for-linux` PR #2266 / v2.30.0 removed this broken custom `desktopCapturer` flow in favor of Chromium's native `setDisplayMediaRequestHandler`.)*

### Root Cause 2: Missing `pipewire` Snap Interface & `core24` AppArmor Denial
Inspecting `snap connections teams-for-linux` and `/var/lib/snapd/apparmor/profiles/snap.teams-for-linux.teams-for-linux` revealed:
1. The `teams-for-linux` snap (`base: core24`) **does not declare the `pipewire` snap plug** in its `/snap/teams-for-linux/2718/meta/snap.yaml`.
2. Even when `org.freedesktop.portal.ScreenCast` hands back a PipeWire file descriptor (`OpenPipeWireRemote`), the `core24` sandbox AppArmor profile blocks direct socket access to `/run/user/1000/pipewire-0` and lacks the `core24` PipeWire compatibility libraries required to negotiate DMA-BUF / MemFD video frames with host PipeWire `1.6.2`.

### Root Cause 3: Default XWayland Launch inside Snap
Without `--ozone-platform=wayland`, the snap runs under XWayland (`DISPLAY=:0`), causing Chromium's X11 capturer to inspect the XWayland root window (which is black/empty on Wayland) whenever the portal fallback triggers.

---

## Investigation 2: Why Chrome PWAs Missed Tray Badges & Notifications on Linux

Switching to native `.deb` Google Chrome PWAs solved screen sharing immediately because Chrome runs unsandboxed against host PipeWire `1.6.2` and `xdg-desktop-portal-kde`. However, it introduced notification and tray gaps across Teams, Outlook, and WhatsApp:

### Root Cause 1: Missing `com.canonical.Unity.LauncherEntry` in Linux Chrome
- Web apps call the Badging API (`navigator.setAppBadge(N)`).
- Binary inspection of `/opt/google/chrome/chrome` confirmed `SetAppBadge` exists in Blink, **but `com.canonical.Unity.LauncherEntry` is completely absent from the Linux Chrome binary**.
- As a result, KDE Plasma's Task Manager (`org.kde.plasma.icontasks`) never receives badge counts from Chrome PWAs.
- Furthermore, the W3C Web App Manifest / Badging specification provides no API for web apps to create an `org.kde.StatusNotifierItem` icon in the KDE System Tray.

### Root Cause 2: No Background Web Push Registration for Teams (`gcm.push_messaging_application_id_map`)
- Inspecting `~/.config/google-chrome/Default/Preferences` showed that while `https://teams.cloud.microsoft:443,*` has `notifications.setting = 1` (Allowed), **`teams.cloud.microsoft` is not registered in `gcm.push_messaging_application_id_map`** (unlike `meet.google.com` and `web.whatsapp.com`).
- Consequently, Teams relies entirely on its active renderer WebSocket/long-polling connection. If the PWA window is closed, or if Chrome's Memory Saver freezes the background renderer, all notifications stop.

### Root Cause 3: Multi-Monitor Focus Suppression & KDE `kded6` Rate-Limiting
- On a 3-monitor KDE Wayland workspace, leaving a PWA window open on a secondary monitor causes Teams/Outlook to suppress desktop notifications when the window is considered visible/active.
- `journalctl --user` logs from `kded6` showed repeated:
  - `kf.notifications: Failed to notify "Created too many similar notifications in quick succession"`
  - `kf.notifications: Playing audio notification failed: File or data not found`
- Normal-urgency notifications from Chrome also auto-expire after 10 seconds (`PopupTimeout=10000` in `~/.config/plasmanotifyrc`), making meeting-start banners easy to miss across 3 monitors.

---

## Investigation 3: Tray Count Missing & Taskbar Badge Stuck at "1" (Chrome 157, Dec 2026)

**Symptoms**: the system tray icon stopped showing the unread count, and the taskbar icon stayed stuck at `1` regardless of the real number.

### Root Cause 1: Chrome 157 PWA window captions no longer include the page title
- `google-chrome-stable` 157.0.8103.78 reports only the app name as the Wayland window caption. A KWin script dump (`workspace.windowList()`) shows the window captions are strictly `Microsoft Teams (PWA)`, `Outlook (PWA)`, and `WhatsApp Web`.
- Previously captions included the page title (e.g., `Microsoft Teams (PWA) - (8) Chat | ...`). Because `org.kde.krunner1.Match` only returns the KWin caption, `(N)` never matched and the count was always `0`.
- **Fix**: the real page title is still exposed on the **AT-SPI accessibility bus** (without the ` - Google Chrome` suffix that regular browser windows have). Each daemon walks the `Google Chrome` AT-SPI application windows, strips Chrome's trailing status annotations (`– Audio playing`, `– Audio muted`, `- High memory usage`, etc.), and parses `(N)` using a strictly start-anchored regex (`^(?:<App Prefix>\s*-\s*)?\((\d[\d,]*)\)`) so chat names or subjects like `Release - (2)` never match. KWin is still used for the match id (focus/raise).
- Live `(N)` AT-SPI titles have been confirmed for all three PWAs: `(3) Chat | ... | Microsoft Teams`, `(578) Inbox - ... - Outlook`, and `(19) WhatsApp`.

### Root Cause 2: Alert path forced the launcher badge to `max(1, count)`
- `_trigger_persistent_meeting_alert()` previously called `launcher_bridge.set_badge(max(1, self.last_unread_count), urgent=True)`. Because `poll_kwin_window()` only republishes the badge on change, an alert firing at 0 unread left a stale `1` forever.
- **Fix**: always publish `max(0, self.last_unread_count)` (the real count) with `urgent=True`.

---

## Investigation 4: Multi-PWA Support (Outlook & WhatsApp) and Multi-Daemon D-Bus Pitfalls

### 1. Outlook & WhatsApp Do Not Expose Full Unread Message Counts in `document.title`
- **Outlook on the web** (`outlook.office.com`) never puts `(N)` in `document.title` natively; it calls `navigator.setAppBadge(N)` (ignored by Linux Chrome) and renders the Inbox unread counter in the Fluent UI folder tree.
- **WhatsApp Web** (`web.whatsapp.com`) in Chrome 157 PWA mode exposed only `web.whatsapp.com` in AT-SPI, and its left-rail **Chats** badge + native `document.title` count **unread chats** (conversations) rather than **total unread messages**.
- **Fix**: Two minimal unpacked MV3 Chrome extensions (`"world": "MAIN"`) mirror the live DOM unread count into `document.title` (falling back to `navigator.setAppBadge` only when the DOM view is unmounted, preventing oscillation on `clearAppBadge()`):
  - [outlook-badge-extension/content.js](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook-badge-extension/content.js): reads the exact Inbox folder unread count from Outlook's folder tree.
  - [whatsapp-badge-extension/content.js](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp-badge-extension/content.js): sums per-chat unread message badges in `#pane-side` and uses the left-rail Chats badge as a floor when unread chats are scrolled out of the virtualized list, while protecting the `(N) ` prefix against WhatsApp overwriting `document.title` with its unread-chat count.

### 2. D-Bus `eavesdrop='true'` `UnknownMethod` Bounce Across Concurrent Daemons
- **Symptom**: Once multiple companions ran concurrently, calling `org.freedesktop.Notifications.Notify` failed with `org.freedesktop.DBus.Error.UnknownMethod`.
- **Root Cause**: Each daemon subscribed with `type='method_call',interface='org.freedesktop.Notifications',member='Notify',eavesdrop='true'` and returned `dbus.lowlevel.HANDLER_RESULT_NOT_YET_HANDLED`. When `libdbus` receives a `method_call` and all filters return `NOT_YET_HANDLED`, it auto-replies `UnknownMethod` back to the caller — racing and beating `plasmashell`'s real reply.
- **Fix**: Return `dbus.lowlevel.HANDLER_RESULT_HANDLED` on every exit path whenever `message.get_type() == dbus.lowlevel.MESSAGE_TYPE_METHOD_CALL and message.get_destination() != self.bus.get_unique_name()`. (Eavesdropping delivers a copy to the listener, so `plasmashell` still receives the real call undisturbed.)

### 3. Cross-Daemon Notification & PipeWire Isolation
- Notification origin matching inspects **only metadata** (`x-kde-origin-name`, `desktop-entry`, `app_name`), never `summary` or `body`, so an Outlook email containing a `teams.microsoft.com` meeting invite never triggers the Teams daemon.
- All companion notifications carry `"x-pwa-companion": True` (plus per-app hints) and are ignored by all three daemons.
- `teams_pwa_companion.py` suppresses its PipeWire incoming-call ringtone fallback whenever another Chrome AT-SPI window reports `Audio playing` (while Teams does not) or within 30s of a non-Teams call notification (e.g., an incoming WhatsApp call).

---

## Solution Architecture

All three daemons ([teams_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/teams_pwa_companion.py), [outlook_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook_pwa_companion.py), [whatsapp_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp_pwa_companion.py)) share the same zero-pip-dependency architecture (`/usr/bin/python3` + `PyQt6`, `dbus-python`, `PyGObject`):

1. **Window Discovery & Focus**: KWin D-Bus (`org.kde.KWin /WindowsRunner`, `org.kde.krunner1`) on KDE Plasma Wayland/X11, with `wmctrl`, `xdotool`, `hyprctl`, `swaymsg`, AT-SPI, and `google-chrome --app-id=...` fallbacks for other Linux desktops.
2. **Unread Count Extraction**: Live AT-SPI page title (`(N) ...`), backed by optional unpacked MV3 Chrome extensions for Outlook and WhatsApp, and D-Bus notification fallback counting when no title count is available.
3. **KDE System Tray (`QSystemTrayIcon` / `StatusNotifierItem`)**: Each daemon composites a red unread badge over its PWA's 128×128 icon and registers independently with `org.kde.StatusNotifierWatcher`.
4. **KDE Taskbar Badges (`com.canonical.Unity.LauncherEntry`)**: Each daemon emits `Update` on its own D-Bus object path (`/com/canonical/unity/launcherentry/{teams,outlook,whatsapp}_pwa`) targeting its PWA's `.desktop` URI.
5. **Distinct Dual-Output PipeWire Audio Alerts** (`pw-play --target=<sink>` across all `alsa_output.*` sinks):
   - **Teams**: `phone-incoming-call.oga` (incoming call + auto-focus + critical popup), `service-login.oga` (meeting started via IndexedDB `.log` tail / notification + auto-focus), `dialog-information.oga` (short chat message blip; Chrome's silent post-blip keep-alive streams are filtered via `parec --monitor-stream` amplitude checks).
   - **Outlook**: `message.oga` (new email), `complete.oga` (calendar reminder).
   - **WhatsApp**: `message-new-instant.oga` (new message), `phone-incoming-call.oga` (incoming call + optional auto-focus).
