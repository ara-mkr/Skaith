#!/usr/bin/env bash
# Launch quAIntitative as a standalone desktop app window on macOS.
URL="${HELIX_URL:-http://127.0.0.1:3000}"

if [ -d "/Applications/Google Chrome.app" ]; then
  exec "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --app="$URL"
elif [ -d "/Applications/Brave Browser.app" ]; then
  exec "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser" --app="$URL"
else
  open "$URL"
fi
