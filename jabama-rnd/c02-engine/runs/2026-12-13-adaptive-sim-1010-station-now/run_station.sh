#!/usr/bin/env bash
# New sim scene "station now" (sim-world 4ff44c4: board (0.523, 0.007) m yaw -89.4 deg, new cam1 mount): the retargeted programs in sim.
# bash <run folder>/run_station.sh <run folder> <try> <program dir> [extra rounds.py args...]
# Goals: default = the NEW-scene seated refs (refs_seated_sim, captured by capture_seated_goals_sim.py at the program's approach1 / pull_out,
# plug seated, sim truth 0); GOAL_ARG="--goal <file>" overrides (H1w / H2 used the OLD-scene goal: look 0 +6.4 / -2.4 mm, -5.3 deg).
# --no-op-check: the cam1 ROIs of op_check
# (holder column, seg_check) are for the old cam1 mount and read OCCLUDED on the new top-down view.
set -u
N=$1; T=$2; P=$3; shift 3
LO=./local-only/vision
G=code/vision/autorun/refs/sim/goals/pullplace-reference
export VISION_BACKEND=sim SIM_RESET_PROGRAM=$P   # sim_reset.py: the hover of the run's program (never the old program's: a direct swing)
~/venvs/ml/bin/python -u $N/sim_reset.py; echo " reset before try $T rc=$?"
bash code/vision/adaptive/cycle_adaptive.sh 1 --no-vlm --no-op-check --program $P ${GOAL_ARG:-} "$@" \
     --set $N/try_$T --state-dir $LO/adaptive-sim/1010-station-$(basename $P)-$T
echo "TRY $T rc=$?"
