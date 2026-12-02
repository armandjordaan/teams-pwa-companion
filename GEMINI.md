# Gemini Agent Instructions (`GEMINI.md`)

See [AGENTS.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/AGENTS.md) and [NOTES.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/NOTES.md) for the complete architecture and root-cause analysis.

## Quick Context for Gemini
- **Target OS**: Kubuntu 26.04, KDE Plasma 6.6.6 Wayland (`kwin_wayland`), PipeWire `1.6.2`.
- **Active Services**:
  - `teams-pwa-companion.service` -> [teams_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/teams_pwa_companion.py)
  - `outlook-pwa-companion.service` -> [outlook_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook_pwa_companion.py) (+ optional [outlook-badge-extension/](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook-badge-extension/manifest.json))
  - `whatsapp-pwa-companion.service` -> [whatsapp_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp_pwa_companion.py) (+ optional [whatsapp-badge-extension/](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp-badge-extension/manifest.json))
- **Important**: The systemd user units point directly to the scripts in this repository. After editing any script, restart its service (e.g. `systemctl --user restart teams-pwa-companion.service`) or run `./install.sh [all|teams|outlook|whatsapp]` and verify status.
- **Dependencies**: Uses system `/usr/bin/python3` (`PyQt6`, `dbus-python`, `PyGObject`). Keep scripts self-contained and dependency-free outside standard Kubuntu packages.
- **Unread count source**: Chrome 157+ no longer puts the page title in KWin window captions. Unread `(N)` counts are read from the AT-SPI accessibility bus (with optional unpacked Chrome MV3 extensions mirroring live DOM unread counts — Inbox unread count for Outlook, total `#pane-side` unread messages for WhatsApp — into `document.title`). Never force taskbar badges to `max(1, count)`; always publish the real count. See [CONTEXT.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/CONTEXT.md).
