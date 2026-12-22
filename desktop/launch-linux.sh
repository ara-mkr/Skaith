#!/usr/bin/env bash
# Launch quAIntitative as a standalone desktop app window on Linux.
URL="${HELIX_URL:-http://127.0.0.1:3000}"

for bin in google-chrome chromium chromium-browser brave-browser; do
  if command -v "$bin" >/dev/null 2>&1; then
    exec "$bin" --app="$URL" >/dev/null 2>&1 &
  fi
done
xdg-open "$URL"
