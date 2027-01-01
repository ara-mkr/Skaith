#!/bin/sh
# Start or resume the forward test from its own frozen copy: trials/forward.sh [start|keep|stop|status]
# `start` ends with the terminal or chat that ran it. `keep` hands the test to macOS, which starts it again
# after a crash, a sign-in or a restart of the computer. It only resumes a test that `start` has set up.
# Everything lives in ~/skaith-forward-trial, apart from the app's own data.
# FORWARD_SET=more trials/forward.sh start: spaces for the models added later, in their own folder, on
# the app as it is on main that day.
# FORWARD_SET=core trials/forward.sh start: idle money at work, with its controls.
# FORWARD_SET=stocks trials/forward.sh start: idle money in US stocks. Rules in studies/forward_stocks.
set -e
home="$HOME/skaith-forward-trial${FORWARD_SET:+-$FORWARD_SET}"
app=HEAD
[ -z "$FORWARD_SET" ] || app=origin/main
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
  cd "$home/code"
  export HELIX_MODE=paper HELIX_ENABLE_FREE_FEEDS=true POLARS_MAX_THREADS=2 OMP_NUM_THREADS=1
  export HELIX_DATA_DIR="$home/data/unused"
  nohup core/.venv/bin/python -m trials.forward run "$home/data" >> "$home/log.txt" 2>&1 &
  echo $! > "$home/PID"; echo "started, process $(cat "$home/PID")" ;;
keep)
  [ -d "$home/code" ] || { echo "There is no test in $home yet. Use start first"; exit 1; }
  if kill -0 "$(cat "$home/PID" 2>/dev/null)" 2>/dev/null; then echo "Already running on its own. Stop it first"; exit 1; fi
  only= # the models this test was started with; any other would spoil it
  [ ! -f "$home/ONLY" ] || only="FORWARD_ONLY=$(cat "$home/ONLY")"
  (cd "$here/../core" && uv run --quiet helix always-on add "test-${FORWARD_SET:-first}" \
    --folder "$home/code" --log "$home/log.txt" --env "FORWARD_SET=$FORWARD_SET" ${only:+--env "$only"} \
    --env HELIX_ENABLE_FREE_FEEDS=true --env POLARS_MAX_THREADS=2 --env OMP_NUM_THREADS=1 \
    --env "HELIX_DATA_DIR=$home/data/unused" --env "PATH=$PATH" \
    -- "$home/code/core/.venv/bin/python" -m trials.forward run "$home/data") ;;
stop)
  (cd "$here/../core" && uv run --quiet helix always-on remove "test-${FORWARD_SET:-first}") ||
    { kill "$(cat "$home/PID")" && echo "stopping"; } ;;
status)
  cd "$home/code" && core/.venv/bin/python -m trials.forward status "$home/data"
  ps -p "$(cat "$home/PID")" -o pid,etime,rss || echo "NOT RUNNING"
  tail -3 "$home/data/events.jsonl" ;;
esac
