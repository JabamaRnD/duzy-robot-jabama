# code/vision/adaptive: adaptive pull-out rounds (KIT-ADR-008 am.5, am.6, am.9)

Each round looks, estimates, corrects, acts and learns; the put-back is vision-aligned centre over centre (am.9).

```
cd TASK-realization
bash code/vision/adaptive/cycle_adaptive.sh 2 --dry-run --no-vlm --no-op-check \
     --frames _tasks/2026-12-12-c03-kitting/01-cell-grasp/part-1/runs/2026-12-13-cycle-pull-0022/cam2/r1_1_approach1.jpg   # no robot
CELL_TOKEN=... bash code/vision/adaptive/cycle_adaptive.sh 5                                                                  # live
python code/vision/adaptive/offline_check.py [--goal teach]                                                                   # saved frames
~/venvs/sim/bin/python -m pytest code/vision/adaptive/test_adaptive.py -q                                                     # 24 tests
```

| File | What |
|---|---|
| `rounds.py` | the round and the cycle (docstring: the sequence, hard / soft decisions, dry-run) |
| `cycle_adaptive.sh` | wrapper: python `~/venvs/ml`, PYTHONPATH, refuses a live run without CELL_TOKEN |
| `correct.py` | tool-frame delta -> joints (DLS + Newton on the FK, 0.2 mm round trip), clamps, guard.check_target on the real tcp poses |
| `prior.py` | EW mean / variance of the applied total of successful rounds -> the next round's start correction; failures apart |
| `learnlog.py` | `rounds.jsonl` lines with per-look C1 labels |
| `align.py` | put-back alignment at pull_out, seat check, release check (seated reference), holder numeric |
| `estimators.py` | benchmark adapters behind one interface (goal_image default; c1 / c2 when present) |
| `checks.py` | op_check.py CLI (`autorun/op_check.py`), Cosmos fallback |
| `cells.py` | monitored move_j (STOP on envelope / mode), FakeCell, fresh stream frames |
| `refs_seated/` | seated references captured on the arm by the main session (cam1 / cam2 at approach1 and pull_out) |

State (main checkout, not in git): `local-only/vision/adaptive/{prior.json, rounds.jsonl, failures.jsonl}`, Jacobians
`local-only/vision/jacobians/{approach1,pull_out}.json` (measured by the first live round: four +-2 mm move_j test moves each).
Run folder: `runs/<date>-adaptive-<HHMM>/` with `report.md`, `adaptive_ops.jsonl`, op_check's `ops.jsonl`, stills.
