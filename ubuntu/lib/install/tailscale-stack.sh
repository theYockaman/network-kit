#!/usr/bin/env bash
set -euo pipefail

# tailscale-stack.sh
# Deploys the Pi-hole + Caddy stack (stacks/tailscale-stack/) on Ubuntu/Debian.
#
# Usage: sudo bash tailscale-stack.sh [options]
#   --dir PATH       Install location (default: /opt/tailscale-stack)
#   --password PW    Pi-hole admin password (default: random, printed once)
#   --uninstall      Stop the stack (data in PATH is kept)
#   --dry-run        Print actions without executing
#   -h, --help       Show this help

TARGET="/opt/tailscale-stack"
PASSWORD=""
DRY_RUN=0
UNINSTALL=0
SRC=""
for c in "$(dirname "${BASH_SOURCE[0]}")/../tailscale-stack" "$(dirname "${BASH_SOURCE[0]}")/../../../stacks/tailscale-stack"; do
    [ -f "$c/docker-compose.yml" ] && SRC="$(cd "$c" && pwd)" && break
done

while [ $# -gt 0 ]; do
    case "$1" in
        --dir) TARGET="$2"; shift 2;;
        --password) PASSWORD="$2"; shift 2;;
        --uninstall) UNINSTALL=1; shift;;
        --dry-run) DRY_RUN=1; shift;;
        -h|--help) sed -n 4,12p "$0" | sed 's/^# \{0,1\}//'; exit 0;;
        *) echo "Unknown option: $1"; exit 2;;
    esac
done

run() { echo "+ $*"; [ "$DRY_RUN" -eq 1 ] || "$@"; }

if [ "$UNINSTALL" -eq 1 ]; then
    [ -d "$TARGET" ] || { echo "Nothing installed at $TARGET"; exit 0; }
    cd "$TARGET" && run docker compose down
    echo "Stack stopped. Remove $TARGET manually to delete its data (etc-pihole, .env)."
    exit 0
fi

[ -n "$SRC" ] || { echo "tailscale-stack files not found"; exit 1; }
command -v tailscale >/dev/null || { echo "Tailscale is required. Run: network-utility install tailscale --up"; exit 1; }

if ! command -v docker >/dev/null; then
    echo "Installing Docker"
    run apt-get update
    run apt-get install -y docker.io docker-compose-v2 || run apt-get install -y docker.io docker-compose-plugin
fi

TS_IP="$(tailscale ip -4 2>/dev/null | head -n1 || true)"
[ -n "$TS_IP" ] || { [ "$DRY_RUN" -eq 1 ] && TS_IP="100.x.x.x" || { echo "Tailscale is not connected (tailscale ip -4 failed)"; exit 1; }; }

run mkdir -p "$TARGET"
run cp -r "$SRC"/. "$TARGET"/

if [ ! -f "$TARGET/.env" ]; then
    [ -n "$PASSWORD" ] || PASSWORD="$(head -c 18 /dev/urandom | base64 | tr -d '/+=')"
    echo "Writing $TARGET/.env (Pi-hole password: $PASSWORD)"
    if [ "$DRY_RUN" -ne 1 ]; then
        sed -e "s|^PIHOLE_PASSWORD=.*|PIHOLE_PASSWORD=$PASSWORD|" \
            -e "s|^TAILSCALE_IP=.*|TAILSCALE_IP=$TS_IP|" \
            "$TARGET/.env.example" > "$TARGET/.env"
        chmod 600 "$TARGET/.env"
    fi
else
    echo "Keeping existing $TARGET/.env"
fi

# Pi-hole needs port 53; Ubuntu's systemd-resolved stub only binds 127.0.0.53, so no conflict on the Tailscale IP.
if [ "$DRY_RUN" -ne 1 ]; then cd "$TARGET"; fi
run docker compose up -d
echo "Done. Install $TARGET/caddy-root.crt on devices (see README section 5):"
echo "  docker cp caddy:/data/caddy/pki/authorities/local/root.crt $TARGET/caddy-root.crt"
