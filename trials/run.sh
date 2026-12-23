#!/bin/sh
# Run a trial module with the app's locked packages plus the harness's own.
cd "$(dirname "$0")/.." || exit 1
export POLARS_MAX_THREADS=1 OMP_NUM_THREADS=1 HELIX_MODE=paper HELIX_ENABLE_FREE_FEEDS=false
exec uv run --frozen --project core --with 'numba==0.66.*' python -m "$@"
