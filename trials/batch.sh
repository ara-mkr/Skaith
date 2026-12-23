#!/bin/sh
# Run a module from a frozen copy of the last commit, so edits here cannot change a run midway.
# Data, finished runs and the log are shared with this checkout.
set -e
here=$(cd "$(dirname "$0")" && pwd)
commit=$(git -C "$here" rev-parse --short HEAD)
copy="${TMPDIR:-/tmp}/skaith-trials-$commit"
if [ ! -d "$copy" ]; then
  mkdir -p "$copy.new" "$here/runs" "$here/results"
  git -C "$here/.." archive HEAD core trials |
    tar -x -C "$copy.new" --exclude 'trials/results*' --exclude 'trials/trials.jsonl'
  for name in data runs results trials.jsonl; do
    ln -s "$here/$name" "$copy.new/trials/$name"
  done
  mv "$copy.new" "$copy"
fi
export POLARS_MAX_THREADS=1 OMP_NUM_THREADS=1 HELIX_MODE=paper HELIX_ENABLE_FREE_FEEDS=false
export TRIAL_COMMIT="$commit" PYTHONPATH="$copy/core:$copy"
cd "$copy"
exec nice -n 15 uv run --frozen --project "$here/../core" --with 'numba==0.66.*' python -m "$@"
