#!/usr/bin/env bash
# Installs Unified Inbox into your GNOME app menu (no sudo needed).
# Works from wherever you cloned the repo.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"

APPS="$HOME/.local/share/applications"
ICONS="$HOME/.local/share/icons/hicolor/256x256/apps"
mkdir -p "$APPS" "$ICONS"

# App icon
cp "$HERE/assets/icon.png" "$ICONS/unified-inbox.png"

# Launcher — substitute the real install path for the __APP_DIR__ placeholder
sed "s|__APP_DIR__|$HERE|g" "$HERE/unified-inbox.desktop" \
  > "$APPS/unified-inbox.desktop"
chmod +x "$APPS/unified-inbox.desktop"

# Refresh caches so it appears immediately
gtk-update-icon-cache "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
update-desktop-database "$APPS" 2>/dev/null || true

echo "Installed. Search 'Unified Inbox' in your GNOME Activities to launch it."
