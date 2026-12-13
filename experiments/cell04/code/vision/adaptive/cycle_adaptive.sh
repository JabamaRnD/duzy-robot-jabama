#!/usr/bin/env bash
# Adaptive pull-out rounds on cell 04 (KIT-ADR-008 am.5, am.6, am.9): look, estimate, correct, act, learn; vision-aligned put-back.
#   cycle_adaptive.sh ROUNDS [--estimator goal_image|c1|c2] [--dry-run] [other rounds.py options]
# Run from TASK-realization/. Live: CELL_TOKEN (and CELL_HOST) in the environment, Jetson stream on 127.0.0.1:8091, Cosmos tunnel on
# 127.0.0.1:8000. The round logic is code/vision/adaptive/rounds.py (see its docstring); this wrapper sets the python and the paths.
# Python: ~/venvs/ml (cell_api from the repo, numpy, scipy, yaml, cv2, onnxruntime); ADAPTIVE_PY overrides it.
set -u
[ $# -ge 1 ] || { echo "usage: cycle_adaptive.sh ROUNDS [--estimator goal_image|c1|c2] [--dry-run] [...]"; exit 2; }
HERE=$(cd "$(dirname "$0")" && pwd)
TASK=$(cd "$HERE/../../.." && pwd)
PY=${ADAPTIVE_PY:-$HOME/venvs/ml/bin/python}
export PYTHONPATH="$TASK/code/cell/forgisx-cell-api:$TASK/code/cell/tools:$TASK/code/vision:$HERE${PYTHONPATH:+:$PYTHONPATH}"
export OP_CHECK_PY=${OP_CHECK_PY:-$PY}
cd "$TASK" || exit 2
case " $* " in
  *" --dry-run "*) ;;
  *) [ -n "${CELL_TOKEN:-}" ] || { echo "REFUSED: CELL_TOKEN is not set (live run)"; exit 3; } ;;
esac
exec "$PY" -u "$HERE/rounds.py" "$@"
