#!/bin/sh
# DEV HUB node: install, update or remove, for the current user only. No sudo.
#
#   sh install.sh                install or update, and start automatically with systemd
#   sh install.sh --no-service   only the devhub-node command
#   sh install.sh --uninstall    remove the program, keep the configuration
#
# If node.py is in the same folder it is used; otherwise the latest release is downloaded and
# its SHA-256 checksum is verified.
set -eu

BASE=${DEVHUB_URL:-https://github.com/Mats324/dev-hub/releases/latest/download}
PROGRAM=${XDG_DATA_HOME:-$HOME/.local/share}/devhub/node.py
CONFIG=${XDG_CONFIG_HOME:-$HOME/.config}/devhub/network.json
COMMAND=$HOME/.local/bin/devhub-node
UNIT=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/devhub-node.service
OLD_UNIT=/etc/systemd/system/devhub-node.service

case ${DEVHUB_LANG:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}} in
    it*) ITALIAN=1 ;;
    *) ITALIAN= ;;
esac
say() { if [ "$ITALIAN" ]; then printf '%s\n' "$2"; else printf '%s\n' "$1"; fi; }
fail() { say "Error: $1" "Errore: $2" >&2; exit 1; }

user_systemd() {
    command -v systemctl >/dev/null 2>&1 || return 1
    # Over SSH or cron the variable may be missing even if the user manager is running.
    if [ -z "${XDG_RUNTIME_DIR:-}" ] && [ -d "/run/user/$(id -u)" ]; then
        XDG_RUNTIME_DIR=/run/user/$(id -u)
        export XDG_RUNTIME_DIR
    fi
    systemctl --user show-environment >/dev/null 2>&1
}

uninstall() {
    if [ -f "$UNIT" ]; then
        if user_systemd; then systemctl --user disable --now devhub-node.service 2>/dev/null || true; fi
        rm -f "$UNIT"
        if user_systemd; then systemctl --user daemon-reload; fi
    fi
    rm -f "$COMMAND" "$PROGRAM"
    rmdir "$(dirname "$PROGRAM")" 2>/dev/null || true
    say "DEV HUB node removed." "Nodo DEV HUB rimosso."
    if [ -f "$CONFIG" ]; then
        say "Configuration kept: $CONFIG" "Configurazione conservata: $CONFIG"
    fi
}

download() {
    if command -v curl >/dev/null 2>&1; then curl -fsSL "$1" -o "$2"
    elif command -v wget >/dev/null 2>&1; then wget -q "$1" -O "$2"
    else fail "curl or wget is needed." "serve curl oppure wget."; fi
}

fetch() {
    # With "curl | sh" $0 is the shell, so nothing next to it is taken by mistake.
    here=$(dirname "$0")
    if [ "$(basename "$0")" = install.sh ] && [ -f "$here/node.py" ]; then
        cp "$here/node.py" "$1/node.py"
        return
    fi
    say "Downloading the latest release" "Scarico l'ultima versione"
    download "$BASE/node.py" "$1/node.py" && download "$BASE/SHA256SUMS" "$1/SHA256SUMS" ||
        fail "download failed: $BASE" "scaricamento non riuscito: $BASE"
    python3 - "$1" <<'PYTHON' || fail "wrong checksum, nothing installed." "impronta diversa, niente installato."
import hashlib, pathlib, sys
folder = pathlib.Path(sys.argv[1])
wanted = [line.split()[0] for line in (folder / "SHA256SUMS").read_text().splitlines()
          if line.split()[1:] == ["node.py"]]
sys.exit([hashlib.sha256((folder / "node.py").read_bytes()).hexdigest()] != wanted)
PYTHON
}

service() {
    if ! user_systemd; then
        say "No systemd for this user: start it yourself with  devhub-node start" \
            "systemd non disponibile per questo utente: avvialo con  devhub-node avvia"
        return
    fi
    mkdir -p "$(dirname "$UNIT")"
    # systemd expands % and needs quotes for spaces.
    path=$(printf '%s' "$PROGRAM" | sed 's/%/%%/g')
    python=$(command -v python3)
    cat > "$UNIT" <<UNIT_FILE
[Unit]
Description=DEV HUB node

[Service]
ExecStart="$python" "$path" start
Restart=on-failure
RestartSec=5
NoNewPrivileges=yes

[Install]
WantedBy=default.target
UNIT_FILE
    systemctl --user daemon-reload
    systemctl --user enable devhub-node.service >/dev/null 2>&1
    systemctl --user restart devhub-node.service
    sleep 1
    systemctl --user is-active --quiet devhub-node.service ||
        fail "the service stopped. See: journalctl --user -u devhub-node -n 30" \
             "il servizio si è fermato. Vedi: journalctl --user -u devhub-node -n 30"
    say "Service running." "Servizio attivo."
    name=$(id -un)
    if [ "$(loginctl show-user "$name" --property=Linger --value 2>/dev/null)" != yes ] &&
        ! loginctl --no-ask-password enable-linger "$name" 2>/dev/null; then
        say "To keep it running after logout and at boot:  sudo loginctl enable-linger $name" \
            "Per tenerlo attivo dopo l'uscita e all'accensione:  sudo loginctl enable-linger $name"
    fi
}

install_node() {
    command -v python3 >/dev/null 2>&1 || fail "python3 is needed." "serve python3."
    python3 -c 'import sys; sys.exit(sys.version_info < (3, 8))' ||
        fail "Python 3.8 or newer is needed." "serve Python 3.8 o più recente."
    if [ "$1" = yes ] && [ -f "$OLD_UNIT" ]; then
        fail "a node from the manual guide is installed. Remove it first, the configuration stays:
  sudo systemctl disable --now devhub-node && sudo rm $OLD_UNIT && sudo systemctl daemon-reload" \
             "c'è un nodo installato con la guida manuale. Toglilo prima, la configurazione resta:
  sudo systemctl disable --now devhub-node && sudo rm $OLD_UNIT && sudo systemctl daemon-reload"
    fi
    TEMPORARY=$(mktemp -d)
    trap 'rm -rf "$TEMPORARY"' EXIT
    fetch "$TEMPORARY"
    version=$(python3 "$TEMPORARY/node.py" --version) ||
        fail "node.py does not start, nothing installed." "node.py non parte, niente installato."
    mkdir -p "$(dirname "$PROGRAM")" "$(dirname "$COMMAND")"
    # Copy next to the destination, then rename: an interruption never leaves half a file.
    cp "$TEMPORARY/node.py" "$PROGRAM.new"
    mv "$PROGRAM.new" "$PROGRAM"
    printf '#!/bin/sh\nexec python3 "%s" "$@"\n' "$PROGRAM" > "$COMMAND"
    chmod 755 "$COMMAND"
    say "Installed: $version" "Installato: $version"
    command -v tailscale >/dev/null 2>&1 ||
        say "Tailscale was not found: install and connect it first." \
            "Tailscale non trovato: installalo e collegalo."
    if [ "$1" = yes ]; then service; fi
    case ":$PATH:" in
        *":$(dirname "$COMMAND"):"*) shown=devhub-node ;;
        *) shown=$COMMAND ;;
    esac
    say "Next:  $shown nodes  then  $shown approve NAME" \
        "Ora:  $shown nodi  poi  $shown approva NOME"
}

# In a function, called last: an interrupted "curl | sh" runs nothing.
main() {
    [ "${HOME:-}" ] || fail "HOME is not set." "HOME non è impostata."
    case ${1:-} in
        '') install_node yes ;;
        --no-service) install_node no ;;
        --uninstall) uninstall ;;
        *) say "Usage: sh install.sh [--no-service | --uninstall]" \
               "Uso: sh install.sh [--no-service | --uninstall]"
           [ "$1" = --help ] || exit 2 ;;
    esac
}
main "$@"
