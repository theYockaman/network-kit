#!/usr/bin/env bash
set -euo pipefail

# install-tailscale-stack.sh (macOS)
# Deploys the Pi-hole + Caddy stack. Requires Docker Desktop (or colima) and Tailscale.
# Usage: bash install-tailscale-stack.sh [--dir ~/tailscale-stack] [--password PW]

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/../stacks/tailscale-stack" && pwd)"
TARGET="$HOME/tailscale-stack"
PASSWORD=""
while [ $# -gt 0 ]; do
    case "$1" in
        --dir) TARGET="$2"; shift 2;;
        --password) PASSWORD="$2"; shift 2;;
        *) echo "Unknown option: $1"; exit 2;;
    esac
done

command -v docker >/dev/null || { echo "Install Docker first: brew install --cask docker"; exit 1; }
TS=$(command -v tailscale || echo /Applications/Tailscale.app/Contents/MacOS/Tailscale)
TS_IP="$("$TS" ip -4 | head -n1)" || { echo "Tailscale is not connected"; exit 1; }

mkdir -p "$TARGET"
cp -R "$SRC"/. "$TARGET"/
if [ ! -f "$TARGET/.env" ]; then
    [ -n "$PASSWORD" ] || PASSWORD="$(head -c 18 /dev/urandom | base64 | tr -d '/+=')"
    echo "Pi-hole password: $PASSWORD"
    sed -e "s|^PIHOLE_PASSWORD=.*|PIHOLE_PASSWORD=$PASSWORD|" -e "s|^TAILSCALE_IP=.*|TAILSCALE_IP=$TS_IP|" \
        "$TARGET/.env.example" > "$TARGET/.env"
    chmod 600 "$TARGET/.env"
fi
cd "$TARGET" && docker compose up -d
echo "Trust the CA: docker cp caddy:/data/caddy/pki/authorities/local/root.crt $TARGET/caddy-root.crt"
echo "  sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain $TARGET/caddy-root.crt"
