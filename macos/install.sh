#!/usr/bin/env bash
set -euo pipefail

APP_NAME="network-utility"
REPO="https://github.com/theYockaman/$APP_NAME.git"
BIN_DIR="/usr/local/bin"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

echo "Downloading $APP_NAME..."
git clone --depth 1 "$REPO" "$tmp/$APP_NAME"

sudo mkdir -p "$BIN_DIR"
sudo cp "$tmp/$APP_NAME/macos/bin/$APP_NAME" "$BIN_DIR/$APP_NAME"
sudo chmod +x "$BIN_DIR/$APP_NAME"

echo "$APP_NAME installed. Run '$APP_NAME' to get started."
