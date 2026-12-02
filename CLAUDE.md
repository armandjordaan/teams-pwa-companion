# Claude Code Instructions (`CLAUDE.md`)

See [CONTEXT.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/CONTEXT.md) for current state and recent changes. See [AGENTS.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/AGENTS.md) and [NOTES.md](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/NOTES.md) for full technical details and D-Bus architecture.

## Quick Reference
- **Daemon Script**: [teams_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/teams_pwa_companion.py)
- **Installer**: [install.sh](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/install.sh)
- **Systemd Service**: `~/.config/systemd/user/teams-pwa-companion.service`

## Development Workflow
- Run `./install.sh` or `systemctl --user restart teams-pwa-companion.service` after editing [teams_pwa_companion.py](file:///home/ajordaan/Documents/teams_for_linux_not_sharing_screen/teams_pwa_companion.py).
- Do not introduce external PyPI packages; the service executes `/usr/bin/python3` with system `PyQt6` and `dbus-python`.
- For the unread count, use AT-SPI (`_atspi_teams_title()`), not the KWin caption: Chrome 157+ window captions are only `Microsoft Teams (PWA)`.
- Git: the repo's remote is `armandjordaan/teams-pwa-companion`; pushing requires the `armandjordaan` GitHub account (`gh auth switch --user armandjordaan`), not `armandjordaan-inovo`. Work on a branch rather than committing directly to `main`.
- Use `org.kde.KWin /WindowsRunner` (`org.kde.krunner1`) for Wayland-compatible window title inspection and window activation.
