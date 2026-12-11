# Claude Code Instructions (`CLAUDE.md`)

See [CONTEXT.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/CONTEXT.md) for current state and recent changes. See [AGENTS.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/AGENTS.md) and [NOTES.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/NOTES.md) for full technical details and D-Bus architecture.

## Quick Reference
- **Daemon Scripts**:
  - [teams_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/teams_pwa_companion.py)
  - [outlook_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook_pwa_companion.py)
  - [whatsapp_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp_pwa_companion.py)
- **Chrome Unread Title Extensions**:
  - [outlook-badge-extension/](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/outlook-badge-extension/manifest.json) (mirrors Outlook Inbox unread count into `document.title`)
  - [whatsapp-badge-extension/](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/whatsapp-badge-extension/manifest.json) (sums `#pane-side` unread message badges into `document.title`, with left-rail chat-count floor)
- **Installer**: [install.sh](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/install.sh) (`./install.sh [all|teams|outlook|whatsapp]`)
- **Notification Logs**: `~/.local/state/pwa-companions/{teams,outlook,whatsapp}-notifications.log` (JSON lines, daily rotation, gzipped, 30-day retention; see AGENTS.md)
- **Systemd Services**: `~/.config/systemd/user/{teams,outlook,whatsapp}-pwa-companion.service`

## Development Workflow
- Run `./install.sh [all|teams|outlook|whatsapp]` or restart the corresponding systemd user service after editing any companion script.
- Do not introduce external PyPI packages; the services execute `/usr/bin/python3` with system `PyQt6`, `dbus-python`, and `PyGObject`.
- For unread counts, use AT-SPI (not KWin captions): Chrome 157+ window captions only show the app name.
- Always return `HANDLER_RESULT_HANDLED` for eavesdropped D-Bus `Notify` `method_call`s so `libdbus` never bounces `UnknownMethod` back to callers.
- Work on a feature branch and open a PR rather than committing directly to `main`.
- Use `org.kde.KWin /WindowsRunner` (`org.kde.krunner1`) for Wayland-compatible window discovery and activation.
