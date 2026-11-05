#!/usr/bin/env bash
# Tests for the tailscale-stack installer and stack files
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
INSTALLER="$REPO_ROOT/ubuntu/lib/install/tailscale-stack.sh"
STACK="$REPO_ROOT/stacks/tailscale-stack"
fail() { echo "✗ $1"; exit 1; }

echo "Running tailscale-stack tests..."

for f in docker-compose.yml Caddyfile .env.example README.md .gitignore docs/caddy.md docs/pihole.md docs/security.md docs/how-it-runs.md; do
    [ -f "$STACK/$f" ] || fail "missing stacks/tailscale-stack/$f"
done
echo "✓ stack files present"

OUT=$(bash "$INSTALLER" --help)
[[ "$OUT" == *"--uninstall"* && "$OUT" == *"--password"* ]] || fail "installer --help incomplete"
echo "✓ installer --help"

if bash "$INSTALLER" --bogus >/dev/null 2>&1; then fail "unknown option should fail"; fi
echo "✓ unknown option rejected"

# Secrets must never be committed
! git -C "$REPO_ROOT" ls-files --error-unmatch "stacks/tailscale-stack/.env" >/dev/null 2>&1 || fail ".env is tracked"
grep -q '^\.env$' "$STACK/.gitignore" || fail ".env not git-ignored"
grep -q '^etc-pihole/$' "$STACK/.gitignore" || fail "etc-pihole not git-ignored"
echo "✓ secrets git-ignored"

OUT=$("$REPO_ROOT/ubuntu/bin/network-utility" help)
[[ "$OUT" == *"tailscale-stack"* ]] || fail "CLI help missing tailscale-stack"
echo "✓ CLI exposes tailscale-stack"
echo "All tailscale-stack tests passed"
