#!/usr/bin/env bash
# Install the Ally RGB Desktop Mode stack: CLI, KDE Plasma applet, udev rule
# and the post-resume service.
#
# Works from a local checkout or via:
#   curl -fsSL https://raw.githubusercontent.com/Dragonk/decky-ally-rgb/main/install-kde.sh | bash
set -euo pipefail

REPO="Dragonk/decky-ally-rgb"
ACTION="${1:-install}"
TMP_DIR=""
trap '[[ -n "${TMP_DIR}" ]] && rm -rf "${TMP_DIR}"' EXIT

if [[ -n "${SUDO_USER:-}" && "${SUDO_USER}" != "root" ]]; then
    TARGET_USER="${SUDO_USER}"
else
    TARGET_USER="${USER:-$(id -un)}"
fi
HOME_DIR="$(getent passwd "${TARGET_USER}" | cut -d: -f6)"
UID_DIR="/run/user/$(id -u "${TARGET_USER}")"

SUDO=""
if [[ "${EUID}" -ne 0 ]]; then
    if ! command -v sudo >/dev/null 2>&1; then
        echo "Error: sudo is required to install the udev rule." >&2
        exit 1
    fi
    SUDO="sudo"
fi

has_kde() {
    # Install the Plasma add-on only where Plasma is actually present. On a
    # GNOME/Bazzite image or a headless system the CLI and the udev rule are
    # still useful, but the applet and its user service are not.
    if [ -x /usr/bin/plasmashell ] || [ -x /usr/bin/startplasma-wayland ]; then
        return 0
    fi
    if command -v pgrep >/dev/null 2>&1 && pgrep -u "${TARGET_USER}" -x plasmashell >/dev/null 2>&1; then
        return 0
    fi
    if [ -d "${HOME_DIR}/.config/plasma" ] || [ -d "${HOME_DIR}/.local/share/plasma" ]; then
        return 0
    fi
    return 1
}

run_as_user() {
    if [[ "${EUID}" -eq 0 && "${TARGET_USER}" != "root" ]]; then
        if command -v runuser >/dev/null 2>&1; then
            runuser -u "${TARGET_USER}" -- env \
                HOME="${HOME_DIR}" \
                XDG_RUNTIME_DIR="${UID_DIR}" \
                DBUS_SESSION_BUS_ADDRESS="unix:path=${UID_DIR}/bus" \
                "$@"
        else
            sudo -u "${TARGET_USER}" env \
                HOME="${HOME_DIR}" \
                XDG_RUNTIME_DIR="${UID_DIR}" \
                DBUS_SESSION_BUS_ADDRESS="unix:path=${UID_DIR}/bus" \
                "$@"
        fi
    else
        "$@"
    fi
}

# Locate a source tree. In this repository the plugin is at the root (the old
# monorepo layout used decky-plugin/, which this script still accepts when run
# from an old checkout).
SELF="$(cd "$(dirname "$0")" 2>/dev/null && pwd || true)"
if [[ -n "${SELF}" && -d "${SELF}/py_modules/ally_rgb" ]]; then
    SRC="${SELF}"
elif [[ -n "${SELF}" && -d "${SELF}/decky-plugin/py_modules/ally_rgb" ]]; then
    SRC="${SELF}/decky-plugin"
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
    SRC="$(find "${TMP_DIR}" -maxdepth 1 -type d -name 'decky-ally-rgb-*' | head -n1)"
    if [[ -z "${SRC}" || ! -d "${SRC}/py_modules/ally_rgb" ]]; then
        echo "Error: could not locate the ally_rgb package in the downloaded archive." >&2
        exit 1
    fi
fi

install_files() {
    echo "1/6 Installing the udev rule for ASUS hidraw access"
    ${SUDO} install -D -m 644 "${SRC}/udev/99-rog-ally-rgb.rules" \
        /etc/udev/rules.d/99-rog-ally-rgb.rules
    ${SUDO} udevadm control --reload-rules || true
    ${SUDO} udevadm trigger --subsystem-match=hidraw --action=change || true
    # RUN= is enough after a real add/change, but apply it immediately too.
    for dev in /dev/hidraw*; do
        [[ -e "${dev}" ]] || continue
        if grep -q 'HID_ID=0003:00000B05:00001B4C' \
            "/sys/class/hidraw/$(basename "${dev}")/device/uevent" 2>/dev/null; then
            ${SUDO} chmod 666 "${dev}" || true
        fi
    done

    echo "2/6 Installing the Python backend to ${HOME_DIR}/.local/share/ally-rgb"
    install -d "${HOME_DIR}/.local/share/ally-rgb/py_modules" "${HOME_DIR}/.local/bin"
    rm -rf "${HOME_DIR}/.local/share/ally-rgb/py_modules/ally_rgb"
    cp -a "${SRC}/py_modules/ally_rgb" "${HOME_DIR}/.local/share/ally-rgb/py_modules/"
    find "${HOME_DIR}/.local/share/ally-rgb/py_modules" -type d -name __pycache__ -prune -exec rm -rf {} +
    find "${HOME_DIR}/.local/share/ally-rgb/py_modules" -name '*.pyc' -delete
    install -m 755 "${SRC}/bin/ally-rgb" "${HOME_DIR}/.local/bin/ally-rgb"

    if has_kde; then
        echo "3/6 Installing the Plasma applet"
        install -d "${HOME_DIR}/.local/share/plasma/plasmoids"
        rm -rf "${HOME_DIR}/.local/share/plasma/plasmoids/org.deck.allyrgb"
        cp -a "${SRC}/plasma/org.deck.allyrgb" "${HOME_DIR}/.local/share/plasma/plasmoids/"
    else
        echo "3/6 KDE Plasma not detected; skipping the applet and tray integration."
    fi

    echo "4/6 Installing the post-resume system unit and sleep hook"
    UNIT_TMP="$(mktemp)"
    sed -e "s|@ALLY_RGB_USER@|${TARGET_USER}|g" \
        -e "s|@ALLY_RGB_HOME@|${HOME_DIR}|g" \
        "${SRC}/systemd/system/ally-rgb-resume.service" > "${UNIT_TMP}"
    ${SUDO} install -D -m 644 "${UNIT_TMP}" /etc/systemd/system/ally-rgb-resume.service
    rm -f "${UNIT_TMP}"
    # The hook starts the system unit after wake; user managers have no
    # suspend.target/hibernate.target and may still be frozen at this point.
    ${SUDO} install -D -m 755 "${SRC}/systemd/system-sleep/90-ally-rgb" \
        /etc/systemd/system-sleep/90-ally-rgb

    if [[ "${EUID}" -eq 0 && "${TARGET_USER}" != "root" ]]; then
        chown -R "${TARGET_USER}:$(id -gn "${TARGET_USER}")" \
            "${HOME_DIR}/.local/bin/ally-rgb" \
            "${HOME_DIR}/.local/share/ally-rgb"
        if has_kde; then
            chown -R "${TARGET_USER}:$(id -gn "${TARGET_USER}")" \
                "${HOME_DIR}/.local/share/plasma/plasmoids/org.deck.allyrgb"
        fi
    fi

    if command -v systemctl >/dev/null 2>&1; then
        # Remove the old (never triggered) user unit from 0.1.27.
        run_as_user systemctl --user disable --now ally-rgb-resume.service || true
        rm -f "${HOME_DIR}/.config/systemd/user/ally-rgb-resume.service"
        for target in suspend hibernate hybrid-sleep suspend-then-hibernate; do
            rm -f "${HOME_DIR}/.config/systemd/user/${target}.target.wants/ally-rgb-resume.service"
        done
        run_as_user systemctl --user daemon-reload || true
        ${SUDO} systemctl daemon-reload || true
    fi

    if has_kde; then
        echo "5/6 Registering the applet and applying the saved profile"
        sleep 1
        if [[ -x "${HOME_DIR}/.local/bin/ally-rgb" ]]; then
            run_as_user "${HOME_DIR}/.local/bin/ally-rgb" apply >/dev/null 2>&1 || true
            run_as_user "${HOME_DIR}/.local/bin/ally-rgb" plasma-tray-add >/dev/null 2>&1 || true
        fi

        echo "6/6 Restarting Plasma shell"
        if command -v systemctl >/dev/null 2>&1; then
            run_as_user systemctl --user restart plasma-plasmashell.service || true
        fi
    else
        echo "5/6 Skipped (no KDE)"
        echo "6/6 Skipped (no KDE)"
    fi

    echo
    echo "Done."
    echo "  CLI:       ${HOME_DIR}/.local/bin/ally-rgb"
    echo "  udev:      /etc/udev/rules.d/99-rog-ally-rgb.rules"
    echo "  Resume:    /etc/systemd/system/ally-rgb-resume.service"
    echo "             /etc/systemd/system-sleep/90-ally-rgb"
    if has_kde; then
        echo "  Applet:    ${HOME_DIR}/.local/share/plasma/plasmoids/org.deck.allyrgb"
        echo
        echo "The applet is marked EnabledByDefault. If it is not in the tray, open"
        echo "tray settings and enable Ally RGB under Application Status."
    else
        echo "  KDE applet: not installed (no Plasma detected)"
    fi
    echo "CLI: ally-rgb json | ally-rgb set mode color_cycle | ally-rgb resume"
}

uninstall_files() {
    echo "Removing the post-resume service and sleep hook"
    if command -v systemctl >/dev/null 2>&1; then
        ${SUDO} systemctl disable --now ally-rgb-resume.service || true
        run_as_user systemctl --user disable --now ally-rgb-resume.service || true
    fi
    ${SUDO} rm -f /etc/systemd/system/ally-rgb-resume.service /etc/systemd/system-sleep/90-ally-rgb
    rm -f "${HOME_DIR}/.config/systemd/user/ally-rgb-resume.service"
    for target in suspend hibernate hybrid-sleep suspend-then-hibernate; do
        rm -f "${HOME_DIR}/.config/systemd/user/${target}.target.wants/ally-rgb-resume.service"
    done

    echo "Removing the CLI and applet"
    rm -f "${HOME_DIR}/.local/bin/ally-rgb"
    rm -rf "${HOME_DIR}/.local/share/ally-rgb"
    rm -rf "${HOME_DIR}/.local/share/plasma/plasmoids/org.deck.allyrgb"

    echo "Removing the udev rule"
    ${SUDO} rm -f /etc/udev/rules.d/99-rog-ally-rgb.rules
    ${SUDO} udevadm control --reload-rules || true
    ${SUDO} udevadm trigger --subsystem-match=hidraw --action=change || true

    if command -v systemctl >/dev/null 2>&1; then
        run_as_user systemctl --user daemon-reload || true
        ${SUDO} systemctl daemon-reload || true
    fi
    echo "Done. Settings in ~/homebrew/settings/Decky Ally RGB were kept."
}

case "${ACTION}" in
    install) install_files ;;
    uninstall) uninstall_files ;;
    *)
        echo "Usage: $0 [install|uninstall]" >&2
        exit 2
        ;;
esac
