#!/bin/sh
# Rebuild every table of docs/TRIAL_REPORT.md from the finished runs: trials/report.sh
# The runs themselves are remade with trials/batch.sh trials.d_settings and friends (many hours).
set -e
cd "$(dirname "$0")/.."
for m in b_read c_read c_extra d_read "d_read sides" c_fixed h_attack c_ai\ read e_read e_why chart; do
  echo "=== $m"
  trials/run.sh trials.$m
done
