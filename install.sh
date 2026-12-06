#!/usr/bin/env bash
set -euo pipefail

REPO="Dragonk/decky-ally-rgb"
RELEASES_URL="https://api.github.com/repos/${REPO}/releases?per_page=100"
PLUGIN_NAME="Decky Ally RGB"

# Resolve target user's home directory even when invoked via sudo.
if [[ -n "${SUDO_USER:-}" && "${SUDO_USER}" != "root" ]]; then
    TARGET_USER="${SUDO_USER}"
    HOME_DIR="$(getent passwd "${TARGET_USER}" | cut -d: -f6)"
else
    TARGET_USER="${USER:-$(id -un)}"
    HOME_DIR="${HOME}"
fi

PLUGINS_DIR="${HOME_DIR}/homebrew/plugins"
PLUGIN_DIR="${PLUGINS_DIR}/${PLUGIN_NAME}"

SUDO=""
if [[ "${EUID}" -ne 0 ]]; then
    SUDO="sudo"
fi

for cmd in curl unzip; do
    if ! command -v "${cmd}" >/dev/null 2>&1; then
        echo "Error: required command '${cmd}' not found." >&2
        exit 1
    fi
done

echo "Fetching the latest Decky Ally RGB release from ${REPO}..."
RELEASES_JSON="$(curl -fsSL "${RELEASES_URL}")"
# Only parse the browser_download_url fields. Release bodies also contain
# URLs (install commands, Decky links), and a broad https:// regex can match
# across the escaped JSON body and produce an invalid URL.
ZIP_URL="$(printf '%s\n' "${RELEASES_JSON}" \
    | grep -oE '"browser_download_url":[[:space:]]*"[^"]+"' \
    | grep -E 'Decky-Ally-RGB-v[^"]+\.zip' \
    | sed -E 's/.*"(https:[^"]+)"/\1/' \
    | sort -uV | tail -n1 || true)"

if [[ -z "${ZIP_URL}" ]]; then
    echo "Error: could not find a Decky Ally RGB (v*) .zip asset in ${REPO} releases." >&2
    echo "See https://github.com/${REPO}/releases" >&2
    exit 1
fi

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}"' EXIT
ZIP_FILE="${TMP_DIR}/decky-ally-rgb.zip"

echo "Downloading ${ZIP_URL}..."
curl -fsSL -L "${ZIP_URL}" -o "${ZIP_FILE}"

echo "Installing to ${PLUGINS_DIR}..."
if [[ -w "${PLUGINS_DIR}" ]] || { [[ ! -d "${PLUGINS_DIR}" ]] && [[ -w "$(dirname "${PLUGINS_DIR}")" ]]; }; then
    mkdir -p "${PLUGINS_DIR}"
    unzip -o -q "${ZIP_FILE}" -d "${PLUGINS_DIR}"
else
    ${SUDO} mkdir -p "${PLUGINS_DIR}"
    ${SUDO} unzip -o -q "${ZIP_FILE}" -d "${PLUGINS_DIR}"
    if [[ -n "${TARGET_USER}" && "${TARGET_USER}" != "root" && -d "${PLUGIN_DIR}" ]]; then
        ${SUDO} chown -R "${TARGET_USER}:${TARGET_USER}" "${PLUGIN_DIR}" || true
    fi
fi

# Apply SELinux context on Bazzite / Fedora-based systems if active.
if command -v chcon >/dev/null 2>&1 && command -v getenforce >/dev/null 2>&1; then
    SELINUX_MODE="$(getenforce 2>/dev/null || true)"
    if [[ -n "${SELINUX_MODE}" && "${SELINUX_MODE}" != "Disabled" && -d "${PLUGIN_DIR}" ]]; then
        echo "Applying SELinux context (${SELINUX_MODE})..."
        ${SUDO} chcon -R -t bin_t "${PLUGIN_DIR}" || true
    fi
fi

# Restart Decky Loader service if present.
if command -v systemctl >/dev/null 2>&1 && systemctl list-unit-files plugin_loader.service >/dev/null 2>&1; then
    echo "Restarting plugin_loader.service..."
    ${SUDO} systemctl restart plugin_loader.service
else
    echo "Note: plugin_loader.service not found; restart Decky Loader manually if needed."
fi

echo "Done. '${PLUGIN_NAME}' installed in ${PLUGIN_DIR}."
