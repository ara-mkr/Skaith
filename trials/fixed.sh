#!/bin/sh
# The 30 comparison dates again, with only the buy-back fix of PR 42 added to the app under test.
set -e
here=$(cd "$(dirname "$0")" && pwd)
copy="${TMPDIR:-/tmp}/skaith-trials-fix42"
if [ ! -d "$copy" ]; then
  mkdir -p "$copy.new" "$here/runs/fix42"
  git -C "$here/.." archive HEAD core trials |
    tar -x -C "$copy.new" --exclude 'trials/results*' --exclude 'trials/trials.jsonl'
  git -C "$here/.." diff b219f5c^ b219f5c -- core/helix | (cd "$copy.new" && patch -p1 -s)
  ln -s "$here/data" "$copy.new/trials/data"
  ln -s "$here/results" "$copy.new/trials/results"
  ln -s "$here/trials.jsonl" "$copy.new/trials/trials.jsonl"
  ln -s "$here/runs/fix42" "$copy.new/trials/runs"
  mv "$copy.new" "$copy"
fi
export POLARS_MAX_THREADS=1 OMP_NUM_THREADS=1 HELIX_MODE=paper HELIX_ENABLE_FREE_FEEDS=false
export TRIAL_COMMIT=fix42 PYTHONPATH="$copy/core:$copy"
cd "$copy"
exec nice -n 15 uv run --frozen --project "$here/../core" --with 'numba==0.66.*' python -c "
from trials.c_replay import run_all
from trials.d_settings import arm
if __name__ == '__main__':
    run_all('C', arm('app', 30), $1)"
