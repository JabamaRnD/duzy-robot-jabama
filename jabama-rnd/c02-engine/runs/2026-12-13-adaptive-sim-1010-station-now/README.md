# 2026-12-13-adaptive-sim-1010-station-now: retargeted programs in the station-now sim scene (KIT-ADR-008 am.19, KIT-ADR-015 am.3)

Sim-world 4ff44c4: board (0.5229, 0.0074) m, yaw -89.4 deg, new cam1 mount (top-down). Programs: pullplace-reference-board-0554 and
pullplace-reference-board-0557-hybrid. `run_station.sh <this folder> <try> <program> [extra]`. Goals: the old-scene sim goals
(refs/sim/goals/pullplace-reference), identical for both programs. --no-op-check: the op_check cam1 ROIs (holder column, seg_check) belong to the
old cam1 mount and read OCCLUDED on the new view (strip at x 606 vs the window 660-684).

Sim truth (offline, cell04_world.yaml 4ff44c4 against 20943d6, with which insert-sim-0520 A1 inserted cleanly): part in the tool frame at the
taught pose, new minus old relation:
| pose / part | 0554 | 0557-hybrid |
|---|---|---|
| lin_pre_insert / port_a | (-2.33, +9.95, -5.46) mm, yaw -7.76 deg | (+0.15, +1.82, +0.28) mm, yaw -0.03 deg |
| approach1 / holder_sfp | (+8.62, -0.05, -0.97) mm, yaw -7.76 deg | the same (holder group shared) |
(before sim-world's holder fix of ~10:15: holders +10 mm in board x)

| Try | Command | Result |
|---|---|---|
| H1 | 0554, holder cycle, --measure-response --ws-write-refs | REFUSED before any motion (rc 3) by the board-reference gate (board_ref.py, KIT-ADR-012 am.3): 0554 has no board_ref.json, so it counts as the OLD board, 162 mm / 6.8 deg from the world board. Waiting for a board declaration of 0554 / 0557-hybrid. |
| H1w | world-1014 holder cycle | no motion: before_round abort (live runs ignored --no-op-check; fixed 7e775f2) |
| H2 | world-1020 (--anchor-groups) holder cycle, OLD-scene goal | look 0 (+6.39, -2.35) mm / -5.25 deg vs truth (-0.03, 0.00): the old-scene goal biases the whole scene; converged to the old goal, grasped (+5.68, -1.27) mm / -5.12 deg off truth; stopped by the coordinator, recovered (open, retrace to hover, reset_plug) |
| H3 | world-1020, NEW goals (capture_seated_goals_sim.py), holder-local | ok 1/1: look 0 holder-local (0.00, -0.02) / scene (+0.01, -0.02) mm, yaw +0.01; grasp 11.9 mm, pull, lift, straight put-back (seat push: no contact in the budget, absolute tcp_dev 3.35 mm = TCP-model artefact), release seated (cam2 strip 0.8), hover; workspace CLEAR 0.3-0.6 |
| I1 | world-1020 --insert (new port goal, capture_port_goal_sim.py) | holder look 0.03 mm, port-local (+0.01, +0.03) mm; inserted with a normal seat load (J2 +0.88 A) but after_insert BACK_OUT on the ABSOLUTE depth 25.29 / 21.78 (SimCell anchored the reported TCP to the nearest OLD taught pose: +3.4 mm z at the port); stopped in the back-out for the SimCell restart |
| I2 | world-1020 --insert, relative depth (ada9f8a), SimCell tcp = T_fix @ FK (11ed4c4) | ok 1/1: holder (0.00, -0.01) mm; port-local (-0.02, +0.03) mm, yaw +0.01 deg vs truth 0; relative depth 22.01 / 21.78 mm, dev 0.33 mm (absolute 21.04 mm / 6.49 mm, logged only); seat 7.2 / 22.0 / 36.7 N, J1-J5 rise at the bottom [0.47, 0.88, 0.62, 0.25, 0.76] A; free-space J1-J5 sum <= 0.056 A; release 25 mm, carry null, the SFP left in Port A; leave and 25 workspace checks CLEAR (0.0-0.6); new seat profile seat_profile_sim.json |
| S1 | world-1020 holder cycle --approach-standoff 20 --capture-goal | standoff look 0.00 mm (captured goal); descent stopped at +14 mm by the step-time ceiling (sim steps 1.8-2.3 s vs 0.34 s nominal, no contact, 1.00 mm travel per step) -> SIM_STEP_OVERHEAD_S |
| S2 / S3 | the same | descent to approach1 with no contact (20 x 1 mm), grasp, pull, lift, put-back (relative seat dev 1.01 mm, absolute 4.94, seat offset (+2.63, -0.20, -2.94) mm), release; hard fail before the return to hover: pull_out read 12.7-14.2 against the approach1 reference (alias of the old side view) -> pull_out gets its own reference. S3: the manual retreat overlapped the run's own post-fail retreat checks (they refused; lesson: wait for ADAPTIVE DONE) |
| S4 | the same, pull_out reference | ok 1/1: standoff look 0.00 mm, no contact down to approach1, grasp 11.9 mm, pull, lift, put-back seated, release, hover; new sim seg refs FULL after the put-back (ratio 6.5, d_full 1.06, d_empty 6.9) |
| J1 | world-1020 --insert --no-port-local --port-goal port_goal_inject_p2.0_m1.5.jpg (jam test) | aim (+2.04, -1.55) mm = 2.5 mm off the port; first NIC contact 1.92 mm left (10 N); STOP only at 0.0 mm (38 N) by the 0.3 A seat-window margin -> lateral rule (c88558f) |
| J2 | the same, lateral rule | link lost mid-transfer (the PC2B ssh tunnel) -> recorded hard fail (bbce5ba); recovered with recover_from_port_side.py |
| J3 | the same, lateral rule | STOP at the first-contact step (1.92 mm left): J1 +0.14 / J5 +0.17 A over the profile, 9.9 N, sim contact depth 0.49 mm |
