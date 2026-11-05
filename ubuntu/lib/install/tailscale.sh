#!/usr/bin/env bash
set -euo pipefail

# setup-tailscale.sh
# Installs Tailscale on Ubuntu and optionally runs `tailscale up` with an auth key or interactive login.
# Usage:
#  sudo bash setup-tailscale.sh --authkey tskey-... --hostname myserver --up
#  bash setup-tailscale.sh --dry-run

AUTHKEY=""
TS_HOSTNAME=""
DRY_RUN=0
DO_UP=0

print_help(){
    cat <<EOF
Usage: $0 [options]

Options:
  --authkey KEY       Tailscale auth key (tskey-...)
  --hostname NAME     Set device hostname for Tailscale
  --up                Run 'tailscale up' after install (requires sudo)
  --dry-run           Print actions but don't modify system
  -h, --help          Show this help
EOF
}

while [[ ${#} -gt 0 ]]; do
    case "$1" in
        --authkey) AUTHKEY="$2"; shift 2;;
        --hostname) TS_HOSTNAME="$2"; shift 2;;
        --up) DO_UP=1; shift;;
        --dry-run) DRY_RUN=1; shift;;
        -h|--help) print_help; exit 0;;
        --) shift; break;;
        *) echo "Unknown option: $1"; print_help; exit 2;;
    esac
done

run_cmd(){
    echo "+ $*"
    if [ "$DRY_RUN" -ne 1 ]; then
        "$@"
    fi
}

echo "Starting Tailscale setup"

# Check if tailscale is already installed
if command -v tailscale >/dev/null 2>&1 && command -v tailscaled >/dev/null 2>&1; then
    echo "Tailscale already installed."
else
    echo "Installing Tailscale (official install script)"
    run_cmd sudo apt-get update
    run_cmd sudo apt-get install -y curl
    echo "+ curl -fsSL https://tailscale.com/install.sh | sh"
    if [ "$DRY_RUN" -ne 1 ]; then
        curl -fsSL https://tailscale.com/install.sh | sh
    fi
fi

if [ "$DO_UP" -eq 1 ]; then
    UP_CMD=(sudo tailscale up)
    [ -n "$AUTHKEY" ] && UP_CMD+=(--authkey "$AUTHKEY")
    [ -n "$TS_HOSTNAME" ] && UP_CMD+=(--hostname "$TS_HOSTNAME")

    # Don't echo the auth key
    echo "Running: tailscale up${TS_HOSTNAME:+ --hostname $TS_HOSTNAME}${AUTHKEY:+ --authkey ****}"
    if [ "$DRY_RUN" -ne 1 ]; then
        "${UP_CMD[@]}"
        echo "tailscale up executed"
    fi
else
    echo "Install complete. Run 'sudo tailscale up' to authenticate this device to your Tailnet."
    if [ -n "$AUTHKEY" ] || [ -n "$TS_HOSTNAME" ]; then
        echo "You can re-run this script with --up to automatically run 'tailscale up' with the provided flags."
    fi
fi

echo "Done"
exit 0
