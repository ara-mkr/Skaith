#!/bin/sh
# The watcher's race between models, on simulated money: trials/watch_race.sh [start|keep|stop|status|address]
# It runs from its own frozen copy in ~/skaith-watch-race, so work on the app does not change it.
# `start` ends when the computer restarts. `keep` hands it to macOS, which starts it again by itself.
set -e
home="$HOME/skaith-watch-race"
here=$(cd "$(dirname "$0")" && pwd)
py="$home/code/core/.venv/bin/python"
case "${1:-status}" in
start)
  if [ ! -d "$home/code" ]; then
    mkdir -p "$home/code" "$home/data"
    git -C "$here/.." archive HEAD core trials | tar -x -C "$home/code"
    git -C "$here/.." rev-parse HEAD > "$home/COMMIT"
    (cd "$home/code/core" && uv sync --frozen --no-dev --group voice --quiet)
  fi
  cd "$home/code"
  export HELIX_MODE=paper PYTHONPATH="$home/code" OMP_NUM_THREADS=2
  # A session of its own: it does not end with the terminal or chat that started it.
  "$py" -c 'import subprocess, sys
p = subprocess.Popen(sys.argv[2:], stdin=subprocess.DEVNULL, stdout=open(sys.argv[1], "a"), stderr=subprocess.STDOUT, start_new_session=True)
print(p.pid)' "$home/log.txt" /usr/bin/caffeinate -is "$py" -m trials.watch_race run "$home/data" > "$home/PID"
  echo "started, process $(cat "$home/PID")" ;;
keep)
  [ -d "$home/code" ] || { echo "Use start first"; exit 1; }
  ! kill -0 "$(cat "$home/PID" 2>/dev/null)" 2>/dev/null || { echo "Already running on its own. Stop it first"; exit 1; }
  (cd "$home/code/core" && .venv/bin/helix always-on add watch-race --folder "$home/code" --log "$home/log.txt" \
    --env "PYTHONPATH=$home/code" --env OMP_NUM_THREADS=2 --env "PATH=$PATH" \
    -- "$py" -m trials.watch_race run "$home/data") ;;
stop)
  (cd "$home/code/core" && .venv/bin/helix always-on remove watch-race) ||
    { pkill -TERM -P "$(cat "$home/PID")"; echo "stopping"; } ;;
address)
  cd "$home/code" && PYTHONPATH="$home/code" "$py" -m trials.watch_race address "$home/data" ;;
status)
  cd "$home/code" && PYTHONPATH="$home/code" "$py" -m trials.watch_race status "$home/data" ;;
esac
