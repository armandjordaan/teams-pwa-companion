#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICE_DIR="${HOME}/.config/systemd/user"
TARGET="${1:-all}"

mkdir -p "${SERVICE_DIR}"

install_service() {
    local service_name="$1"
    local script_path="$2"
    local description="$3"
    local service_file="${SERVICE_DIR}/${service_name}.service"

    chmod +x "${script_path}"
    cat > "${service_file}" <<EOF
[Unit]
Description=${description}
After=graphical-session.target plasma-workspace.target plasma-plasmashell.service org.gnome.Shell@wayland.service org.gnome.Shell@x11.service
PartOf=graphical-session.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 ${script_path}
Restart=on-failure
RestartSec=3

[Install]
WantedBy=graphical-session.target
EOF
}

SERVICES=()

if [[ "${TARGET}" == "all" || "${TARGET}" == "teams" ]]; then
    install_service \
        "teams-pwa-companion" \
        "${SCRIPT_DIR}/teams_pwa_companion.py" \
        "System Tray, Unread Badge & Meeting Alert Companion for Microsoft Teams PWA"
    SERVICES+=("teams-pwa-companion.service")

    # Remove duplicate Chrome PWA autostart entry if present
    if [[ -f "${HOME}/.config/autostart/chrome-ompifgpmddkgmclendfeacglnodjjndh-Default_1_.desktop" ]]; then
        rm -f "${HOME}/.config/autostart/chrome-ompifgpmddkgmclendfeacglnodjjndh-Default_1_.desktop"
        echo "Removed duplicate autostart entry: chrome-ompifgpmddkgmclendfeacglnodjjndh-Default_1_.desktop"
    fi
fi

if [[ "${TARGET}" == "all" || "${TARGET}" == "outlook" ]]; then
    install_service \
        "outlook-pwa-companion" \
        "${SCRIPT_DIR}/outlook_pwa_companion.py" \
        "System Tray, Unread Badge & Email Alert Companion for Microsoft Outlook PWA"
    SERVICES+=("outlook-pwa-companion.service")
fi

if [[ "${TARGET}" == "all" || "${TARGET}" == "whatsapp" ]]; then
    install_service \
        "whatsapp-pwa-companion" \
        "${SCRIPT_DIR}/whatsapp_pwa_companion.py" \
        "System Tray, Unread Badge & Alert Companion for WhatsApp Web PWA"
    SERVICES+=("whatsapp-pwa-companion.service")
fi

if [[ ${#SERVICES[@]} -eq 0 ]]; then
    echo "Usage: $0 [all|teams|outlook|whatsapp]" >&2
    exit 1
fi

systemctl --user daemon-reload
for svc in "${SERVICES[@]}"; do
    systemctl --user enable --now "${svc}"
    systemctl --user restart "${svc}"
    echo "${svc} is now enabled and running!"
    systemctl --user status "${svc}" --no-pager
done
