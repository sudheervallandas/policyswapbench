#!/usr/bin/env bash
# Rebuild every data file, run the baselines and the tests.
# Usage: ./run_all.sh            (uses `python` on PATH, with requirements.txt installed)
#        PSB_PY=/path/python ./run_all.sh
set -euo pipefail
cd "$(dirname "$0")"
PY="${PSB_PY:-python}"
export PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}"
"$PY" -m psb.generate
"$PY" -m psb.baselines > /dev/null
"$PY" -m pytest -q tests
echo "Done. Results: results/baselines.md"
