#!/bin/sh
# Start or resume the forward test from its own frozen copy: trials/forward.sh [start|stop|status]
# Everything lives in ~/skaith-forward-trial, apart from the app's own data.
# FORWARD_SET=core trials/forward.sh start: idle money at work, with its controls.
# FORWARD_SET=stocks trials/forward.sh start: idle money in US stocks. Rules in studies/forward_stocks.
# FORWARD_SET=chatgpt|free|claude trials/forward.sh start: spaces for the models added later. Each
# group has its own folder, start day and controls. All use one tested version of the app.
set -e
home="$HOME/skaith-forward-trial${FORWARD_SET:+-$FORWARD_SET}"
case "$FORWARD_SET" in
"") app=HEAD ;;
chatgpt | free | claude) app=d5eabc8 ;;
*) app=origin/main ;;
esac
here=$(cd "$(dirname "$0")" && pwd)
case "${1:-status}" in
start)
  if [ ! -d "$home/code" ]; then
    mkdir -p "$home/code" "$home/data"
    git -C "$here/.." archive "$app" core | tar -x -C "$home/code"
    git -C "$here/.." archive HEAD trials | tar -x -C "$home/code"
    git -C "$here/.." rev-parse "$app" HEAD > "$home/COMMIT"
    (cd "$home/code/core" && uv sync --frozen --no-dev --quiet)
  fi
  # FORWARD_ONLY=a,b picks the models that answered on the first day. It is kept for later restarts.
  [ -z "$FORWARD_ONLY" ] || [ -f "$home/ONLY" ] || echo "$FORWARD_ONLY" > "$home/ONLY"
  [ ! -f "$home/ONLY" ] || export FORWARD_ONLY="$(cat "$home/ONLY")"
  cd "$home/code"
  export HELIX_MODE=paper HELIX_ENABLE_FREE_FEEDS=true POLARS_MAX_THREADS=2 OMP_NUM_THREADS=1
  export HELIX_DATA_DIR="$home/data/unused"
  nohup core/.venv/bin/python -m trials.forward run "$home/data" >> "$home/log.txt" 2>&1 &
  echo $! > "$home/PID"; echo "started, process $(cat "$home/PID")" ;;
stop) kill "$(cat "$home/PID")" && echo "stopping" ;;
status)
  cd "$home/code" && core/.venv/bin/python -m trials.forward status "$home/data"
  ps -p "$(cat "$home/PID")" -o pid,etime,rss || echo "NOT RUNNING"
  tail -3 "$home/data/events.jsonl" ;;
esac
