#!/bin/sh
# The arena, from its own frozen copy in ~/skaith-arena: trials/arena.sh [start|stop|status|read]
set -e
home="$HOME/skaith-arena"
here=$(cd "$(dirname "$0")" && pwd)
case "${1:-status}" in
start)
  if [ ! -d "$home/code" ]; then
    mkdir -p "$home/code" "$home/data"
    git -C "$here/.." archive HEAD core trials | tar -x -C "$home/code"
    git -C "$here/.." rev-parse HEAD > "$home/COMMIT"
    (cd "$home/code/core" && uv sync --frozen --no-dev --quiet)
  fi
  cd "$home/code"
  export HELIX_MODE=paper HELIX_ENABLE_FREE_FEEDS=true
  nohup core/.venv/bin/python -m trials.arena run "$home/data" >> "$home/log.txt" 2>&1 &
  echo $! > "$home/PID"; echo "started, process $(cat "$home/PID")" ;;
stop) kill "$(cat "$home/PID")" && echo "stopping" ;;
status|read) cd "$home/code" && core/.venv/bin/python -m trials.arena "$1" "$home/data" ;;
esac
