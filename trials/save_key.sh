#!/bin/sh
# Copy the OpenRouter key in the browser, then run: sh trials/save_key.sh
# Moves it from the clipboard to the Keychain. It is never shown, logged or put in a command line.
name="${1:-skaith-trial-openrouter}"
key=$(pbpaste | tr -d '[:space:]')
case "$key" in
sk-or-v1-*) [ ${#key} -eq 73 ] || { echo "That key looks cut off. Copy it again."; exit 1; } ;;
*) echo "The clipboard does not hold an OpenRouter key. Copy it again, then run this again."; exit 1 ;;
esac
printf 'add-generic-password -U -a trial -s %s -w %s\n' "$name" "$key" | security -i || exit 1
printf '' | pbcopy
echo "Saved. The free models start by themselves within a minute."
