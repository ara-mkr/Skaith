#!/bin/sh
# The fast lane on simulated money: trials/fast_lane.sh [start|stop|status]. Rules in studies/fast_lane/README.md.
# It runs from its own frozen copy in ~/skaith-fast-lane with the Python of the watcher's race, and macOS keeps it running.
set -e
home="$HOME/skaith-fast-lane"
race="$HOME/skaith-watch-race/code/core/.venv/bin"
here=$(cd "$(dirname "$0")" && pwd)
paths="$home/code:$home/code/core"
case "${1:-status}" in
start)
  if [ ! -d "$home/code" ]; then
    mkdir -p "$home/code" "$home/data"
    git -C "$here/.." archive HEAD core trials | tar -x -C "$home/code"
    git -C "$here/.." rev-parse HEAD > "$home/COMMIT"
  fi
  "$race/helix" always-on add fast-lane --folder "$home/code" --log "$home/log.txt" \
    --env "PYTHONPATH=$paths" --env OMP_NUM_THREADS=2 --env "PATH=$PATH" \
    -- "$race/python" -m trials.fast_lane run "$home/data" ;;
stop) "$race/helix" always-on remove fast-lane ;;
status) cd "$home/code" && PYTHONPATH="$paths" "$race/python" -m trials.fast_lane status "$home/data" ;;
esac
