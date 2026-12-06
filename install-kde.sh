#!/usr/bin/env bash
# Install the Ally RGB CLI + KDE Plasma applet (Desktop Mode).
# Works from a local checkout or via:
#   curl -fsSL https://raw.githubusercontent.com/Dragonk/decky-ally-rgb/main/install-kde.sh | bash
set -euo pipefail

REPO="Dragonk/decky-ally-rgb"
TMP_DIR=""
trap '[[ -n "${TMP_DIR}" ]] && rm -rf "${TMP_DIR}"' EXIT

SELF="$(cd "$(dirname "$0")" 2>/dev/null && pwd || true)"
if [[ -n "${SELF}" && -d "${SELF}/decky-plugin/py_modules/ally_rgb" ]]; then
    SRC="${SELF}"
else
    command -v curl >/dev/null 2>&1 || { echo "Error: curl is required." >&2; exit 1; }
    command -v tar >/dev/null 2>&1 || { echo "Error: tar is required." >&2; exit 1; }
    TMP_DIR="$(mktemp -d)"
    RELEASES_JSON="$(curl -fsSL "https://api.github.com/repos/${REPO}/releases?per_page=100" || true)"
    TAG="$(printf '%s\n' "${RELEASES_JSON}" \
        | grep -oE '"tag_name":[[:space:]]*"v[^"]+"' \
        | cut -d'"' -f4 | sort -uV | tail -n1 || true)"
    ARCHIVE_URL="https://github.com/${REPO}/archive/refs/heads/main.tar.gz"
    if [[ -n "${TAG}" ]]; then
        ARCHIVE_URL="https://github.com/${REPO}/archive/refs/tags/${TAG}.tar.gz"
    fi
    echo "Downloading ${ARCHIVE_URL}..."
    curl -fsSL "${ARCHIVE_URL}" | tar -xz -C "${TMP_DIR}"
    SRC="${TMP_DIR}/decky-ally-rgb-${TAG#v}"
    if [[ ! -d "${SRC}" ]]; then
        SRC="$(find "${TMP_DIR}" -maxdepth 1 -type d -name 'decky-ally-rgb-*' | head -n1)"
    fi
    if [[ -z "${SRC}" || ! -d "${SRC}/decky-plugin/py_modules/ally_rgb" ]]; then
        echo "Error: could not locate decky-ally-rgb in the downloaded archive." >&2
        exit 1
    fi
fi

HOME_DIR="${HOME}"
if [[ -n "${SUDO_USER:-}" && "${SUDO_USER}" != "root" ]]; then
    HOME_DIR="$(getent passwd "${SUDO_USER}" | cut -d: -f6)"
fi

SUDO=""
if [[ "${EUID}" -ne 0 ]]; then
    SUDO="sudo"
fi

echo "1/5 Installing udev rule for ASUS hidraw access"
RULE_FILE="/etc/udev/rules.d/99-rog-ally-rgb.rules"
RULE_LINE='SUBSYSTEM=="hidraw", ATTRS{idVendor}=="0b05", ATTRS{idProduct}=="1b4c", TAG+="uaccess", MODE="0666"'
if [[ -n "${SUDO}" ]] && ! command -v sudo >/dev/null 2>&1; then
    echo "  Warning: sudo not found; the KDE applet will not be able to write to /dev/hidraw*." >&2
else
    printf '%s\n' "${RULE_LINE}" | ${SUDO} tee "${RULE_FILE}" >/dev/null
    ${SUDO} udevadm control --reload-rules || true
    ${SUDO} udevadm trigger --subsystem-match=hidraw --action=change || true
    # Apply immediately to already-created nodes; the udev rule covers reboots.
    for dev in /dev/hidraw*; do
        [[ -e "${dev}" ]] || continue
        if grep -q 'HID_ID=0003:00000B05:00001B4C' "/sys/class/hidraw/$(basename "${dev}")/device/uevent" 2>/dev/null; then
            ${SUDO} chmod 666 "${dev}" || true
        fi
    done
    echo "  Installed ${RULE_FILE} (ASUS hidraw -> 0666)"
fi

echo "2/5 Installing Python backend to ${HOME_DIR}/.local/share/ally-rgb"
install -d "${HOME_DIR}/.local/share/ally-rgb/py_modules" "${HOME_DIR}/.local/bin"
rm -rf "${HOME_DIR}/.local/share/ally-rgb/py_modules/ally_rgb"
cp -a "${SRC}/decky-plugin/py_modules/ally_rgb" "${HOME_DIR}/.local/share/ally-rgb/py_modules/"
install -m 755 "${SRC}/bin/ally-rgb" "${HOME_DIR}/.local/bin/ally-rgb"

echo "3/5 Installing Plasma applet"
install -d "${HOME_DIR}/.local/share/plasma/plasmoids"
rm -rf "${HOME_DIR}/.local/share/plasma/plasmoids/org.deck.allyrgb"
cp -a "${SRC}/plasma/org.deck.allyrgb" "${HOME_DIR}/.local/share/plasma/plasmoids/"

echo "4/5 Adding Ally RGB to the system tray"
TRAY_CMD="${HOME_DIR}/.local/bin/ally-rgb"
TRAY_RESULT=""
if [[ -x "${TRAY_CMD}" ]]; then
    if [[ "${HOME_DIR}" == "${HOME}" ]]; then
        TRAY_RESULT="$("${TRAY_CMD}" plasma-tray-add 2>&1 || true)"
    elif [[ -n "${SUDO_USER:-}" ]] && command -v sudo >/dev/null 2>&1; then
        TRAY_RESULT="$(sudo -u "${SUDO_USER}" env HOME="${HOME_DIR}" \
            DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$(id -u "${SUDO_USER}")/bus" \
            "${TRAY_CMD}" plasma-tray-add 2>&1 || true)"
    fi
fi
if [[ "${TRAY_RESULT}" == *'"ok":true'* ]]; then
    echo "  Registered in the notification area."
else
    echo "  Ally RGB is marked EnabledByDefault; the system tray will load it after restart."
fi

echo "5/5 Restarting Plasma shell"
if [[ "${HOME_DIR}" == "${HOME}" ]] && command -v systemctl >/dev/null 2>&1; then
    systemctl --user restart plasma-plasmashell.service || true
elif [[ -n "${SUDO_USER:-}" ]] && command -v sudo >/dev/null 2>&1; then
    sudo -u "${SUDO_USER}" systemctl --user restart plasma-plasmashell.service || true
fi

if [[ "${HOME_DIR}" != "${HOME}" ]]; then
    echo "  Run this installer as the desktop user, not via sudo, to place the applet automatically."
fi

echo
echo "Done. Ally RGB should be in the notification area next to Ally DSP."
echo "If it is not, open the tray settings and enable Ally RGB under Application Status."
echo "CLI: ally-rgb json | ally-rgb set mode color_cycle | ally-rgb set brightness 30"
echo "Troubleshooting: ally-rgb diagnose"
