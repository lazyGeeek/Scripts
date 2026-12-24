#!/usr/bin/env bash
#
# Kali setup: Go, Neovim, JetBrainsMono Nerd Font.
# PATH entries are added to ~/.zshrc (Kali's default shell).
#
# Override defaults with env vars, e.g.:
#   GO_VERSION=1.23.4 ./setup_kali.sh

set -Eeuo pipefail   # -E: ERR trap also fires inside functions

# -----------------------------
# Colors
# -----------------------------

if [[ -t 1 ]]; then
    C_RED=$'\e[31m'; C_GRN=$'\e[32m'; C_YLW=$'\e[33m'
    C_BLU=$'\e[34m'; C_BLD=$'\e[1m';  C_RST=$'\e[0m'
else
    C_RED=""; C_GRN=""; C_YLW=""; C_BLU=""; C_BLD=""; C_RST=""
fi

info() { printf '%s[*]%s %s\n' "$C_BLU" "$C_RST" "$*"; }
ok()   { printf '%s[+]%s %s\n' "$C_GRN" "$C_RST" "$*"; }
warn() { printf '%s[!]%s %s\n' "$C_YLW" "$C_RST" "$*"; }
err()  { printf '%s[-]%s %s\n' "$C_RED" "$C_RST" "$*" >&2; }

# -----------------------------
# Error handling / cleanup
# -----------------------------

TMP_DIR="$(mktemp -d -t setup_kali.XXXXXX)"
trap 'rm -rf "$TMP_DIR"' EXIT
trap 'err "Command failed (line $LINENO): $BASH_COMMAND"' ERR

# -----------------------------
# Architecture
# -----------------------------

case "$(uname -m)" in
    x86_64)        GO_ARCH="amd64"; NVIM_ARCH="x86_64" ;;
    aarch64|arm64) GO_ARCH="arm64"; NVIM_ARCH="arm64"  ;;
    *) err "Unsupported architecture: $(uname -m)"; exit 1 ;;
esac

# -----------------------------
# Configuration
# -----------------------------

GO_VERSION="${GO_VERSION:-}"          # empty = latest stable
GO_INSTALL_DIR="/usr/local/go"
GOPATH_DIR="${HOME}/.go"
GO_BIN_DIR="${GOPATH_DIR}/bin"
GO_MODCACHE="${GOPATH_DIR}/pkg/mod"

NVIM_URL="https://github.com/neovim/neovim/releases/latest/download/nvim-linux-${NVIM_ARCH}.tar.gz"
NVIM_INSTALL_DIR="/opt/nvim"

FONT_VERSION="${FONT_VERSION:-v3.5.1}"
FONT_URL="https://github.com/ryanoasis/nerd-fonts/releases/download/${FONT_VERSION}/JetBrainsMono.zip"
FONT_DIR="${HOME}/.local/share/fonts/JetBrainsMono"

ZSHRC="${HOME}/.zshrc"
PATH_CHANGED=0

# -----------------------------
# Helpers
# -----------------------------

require_command() {
    local missing=()
    for c in "$@"; do
        command -v "$c" >/dev/null 2>&1 || missing+=("$c")
    done
    if (( ${#missing[@]} )); then
        err "Missing required commands: ${missing[*]}"
        exit 1
    fi
}

download_file() {
    local url="$1" output="$2"
    info "Downloading ${url##*/}"
    curl --fail --location --retry 3 --silent --show-error --output "$output" "$url"
}

add_to_path() {
    local entry="$1"
    local line="export PATH=\"\$PATH:${entry}\""
    touch "$ZSHRC"
    if ! grep -Fqx "$line" "$ZSHRC"; then
        printf '%s\n' "$line" >> "$ZSHRC"
        PATH_CHANGED=1
        ok "Added to PATH in ~/.zshrc: $entry"
    fi
}

resolve_go_version() {
    if [[ -z "$GO_VERSION" ]]; then
        GO_VERSION="$(curl --fail --silent --show-error 'https://go.dev/VERSION?m=text' | head -n1)"
        GO_VERSION="${GO_VERSION#go}"
    fi
    [[ -n "$GO_VERSION" ]] || { err "Could not determine Go version"; return 1; }
}

# -----------------------------
# Installers
# -----------------------------

install_go() {
    resolve_go_version
    info "${C_BLD}Installing Go ${GO_VERSION} (${GO_ARCH})${C_RST}"

    local archive="${TMP_DIR}/go.tar.gz"
    download_file "https://go.dev/dl/go${GO_VERSION}.linux-${GO_ARCH}.tar.gz" "$archive"

    sudo rm -rf "$GO_INSTALL_DIR"
    sudo tar -C /usr/local -xzf "$archive"

    mkdir -p "$GO_BIN_DIR" "$GO_MODCACHE"
    "${GO_INSTALL_DIR}/bin/go" env -w "GOPATH=${GOPATH_DIR}" "GOBIN=${GO_BIN_DIR}" "GOMODCACHE=${GO_MODCACHE}"

    add_to_path "${GO_INSTALL_DIR}/bin"
    add_to_path "$GO_BIN_DIR"

    ok "Go $("${GO_INSTALL_DIR}/bin/go" version | awk '{print $3}') installed"
}

install_nvim() {
    info "${C_BLD}Installing Neovim (${NVIM_ARCH})${C_RST}"

    local archive="${TMP_DIR}/nvim.tar.gz"
    download_file "$NVIM_URL" "$archive"

    tar -C "$TMP_DIR" -xzf "$archive"
    sudo rm -rf "$NVIM_INSTALL_DIR"
    sudo mv "${TMP_DIR}/nvim-linux-${NVIM_ARCH}" "$NVIM_INSTALL_DIR"

    add_to_path "${NVIM_INSTALL_DIR}/bin"

    ok "$("${NVIM_INSTALL_DIR}/bin/nvim" --version | head -n1) installed"
}

install_font() {
    info "${C_BLD}Installing JetBrainsMono Nerd Font ${FONT_VERSION}${C_RST}"
    require_command unzip fc-cache

    local archive="${TMP_DIR}/JetBrainsMono.zip"
    download_file "$FONT_URL" "$archive"

    mkdir -p "$FONT_DIR"
    unzip -o -q "$archive" -d "$FONT_DIR"
    fc-cache -f "$FONT_DIR" >/dev/null

    ok "Font installed to ${FONT_DIR}"
}

# -----------------------------
# Main
# -----------------------------

require_command curl sudo tar grep

while true; do
    printf '\n%sKali setup%s\n' "$C_BLD" "$C_RST"
    echo "  1) Go"
    echo "  2) Neovim"
    echo "  3) JetBrainsMono Nerd Font"
    echo "  4) All"
    echo "  q) Quit"

    if ! read -r -p "> " choice; then
        echo; break                       # Ctrl-D
    fi

    case "${choice,,}" in
        1) install_go ;;
        2) install_nvim ;;
        3) install_font ;;
        4) install_go; install_nvim; install_font ;;
        q|5) break ;;
        *) warn "Invalid option: ${choice}" ;;
    esac
done

if (( PATH_CHANGED )); then
    warn "PATH updated. Run: source ~/.zshrc  (or open a new terminal)"
fi
