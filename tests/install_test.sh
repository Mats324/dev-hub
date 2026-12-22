#!/bin/sh
# Prova install.sh in una HOME temporanea. Con --service prova anche systemd: solo su
# macchine usa e getta, come i runner della CI.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
server=
trap 'if [ "$server" ]; then kill "$server"; fi; rm -rf "$work"' EXIT
check() { if ! eval "$2"; then echo "NO: $1"; exit 1; fi; echo "ok: $1"; }

if [ "${1:-}" != --service ]; then
    export HOME="$work/ho me" DEVHUB_LANG=en
    unset XDG_DATA_HOME XDG_CONFIG_HOME
    mkdir -p "$HOME" "$work/site"
fi
node=$HOME/.local/bin/devhub-node
tr -d '\r' < "$root/install.sh" > "$work/install.sh"

if [ "${1:-}" = --service ]; then
    cp "$root/src/devhub/node.py" "$work/node.py"
    sh "$work/install.sh"
    check "servizio attivo" 'systemctl --user is-active --quiet devhub-node'
    check "parte da solo" 'systemctl --user is-enabled --quiet devhub-node'
    first=$(systemctl --user show devhub-node --property=MainPID --value)
    sh "$work/install.sh"
    check "aggiornare riavvia" '[ "$first" != "$(systemctl --user show devhub-node --property=MainPID --value)" ]'
    sh "$work/install.sh" --uninstall
    check "servizio tolto" '! systemctl --user cat devhub-node >/dev/null 2>&1'
    exit 0
fi

tr -d '\r' < "$root/src/devhub/node.py" > "$work/site/node.py"
(cd "$work/site" && sha256sum node.py > SHA256SUMS)
python3 -m http.server 18766 --bind 127.0.0.1 --directory "$work/site" >/dev/null 2>&1 &
server=$!
sleep 1
export DEVHUB_URL=http://127.0.0.1:18766

sh -s -- --no-service < "$work/install.sh"
check "scaricato e avviabile, HOME con spazi" '"$node" --version | grep -q "devhub node"'
"$node" set port 48000 >/dev/null
sh -s -- --no-service < "$work/install.sh"
check "aggiornare conserva la configurazione" '"$node" settings | grep -q 48000'
before=$(cksum "$HOME/.local/share/devhub/node.py")
echo "# manomesso" >> "$work/site/node.py"
check "impronta sbagliata rifiutata" '! sh -s -- --no-service < "$work/install.sh" 2>/dev/null'
check "il programma di prima resta" '[ "$before" = "$(cksum "$HOME/.local/share/devhub/node.py")" ]'
check "opzione sconosciuta rifiutata" '! sh "$work/install.sh" --boh >/dev/null'
sh "$work/install.sh" --uninstall
check "programma tolto" '[ ! -e "$node" ] && [ ! -e "$HOME/.local/share/devhub" ]'
check "configurazione conservata" '[ -f "$HOME/.config/devhub/network.json" ]'
