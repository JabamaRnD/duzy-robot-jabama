#!/usr/bin/env python3
"""SimCell only (station-now scene): the new-scene cam2 / cam1 goal at the program's port look pose (lin_pre_insert) with the plug HELD (sim
truth 0 for a program whose port group matches the world, e.g. world-1020). Motion = the round's own checked chain, move_j only: hover ->
approach1 (open) -> close 40 N -> pull_out -> lift_up -> side vias (side_approach.json) -> lin_pre_insert; grab; back the same way -> pull_out
-> approach1 -> open -> hover; reset_plug. Writes code/vision/autorun/refs/sim/goals/<program>/lin_pre_insert_{cam2,cam1}.jpg.
    VISION_BACKEND=sim ~/venvs/ml/bin/python capture_port_goal_sim.py TASK PROGRAM [DX_MM DY_MM OUT.jpg]
With DX DY OUT: the goal is rendered at lin_pre_insert + (DX, DY) mm tool frame (an INJECTED aim error for the jam test: the real port does
not move) and written to OUT only."""
import json, os, pathlib, sys, time, urllib.request
assert os.environ.get("VISION_BACKEND") == "sim"
TASK, PROG = pathlib.Path(sys.argv[1]), sys.argv[2]
INJ = (float(sys.argv[3]), float(sys.argv[4]), pathlib.Path(sys.argv[5])) if len(sys.argv) > 5 else None
sys.path[:0] = [str(TASK / "code/vision/adaptive"), str(TASK / "code/vision"), str(TASK / "code/cell/forgisx-cell-api")]
import backend, common as C, correct  # noqa: E402
assert backend.is_sim() and "CELL_TOKEN" not in os.environ
api = lambda p="state": json.loads(urllib.request.urlopen(backend.stream_url() + "/api/" + p, timeout=30).read().decode())  # noqa: E731
c = backend.cell(timeout_s=120); fr = backend.frames()
P = C.taught_poses(PROG)
vias = [v["joints"] for v in json.loads((C.program_dir(PROG) / "side_approach.json").read_text())["via"]]
GOALS = TASK / "code/vision/autorun/refs/sim/goals" / pathlib.Path(PROG).name; GOALS.mkdir(parents=True, exist_ok=True)
mv = lambda name, q, sp: print(name, c.move_j(q, speed=sp))  # noqa: E731
assert api()["carry"] is None
print("open", c.gripper_move(0.1, 20)); time.sleep(1.5)
mv("hover", P["pre_connector1"]["joints"], 0.1); mv("approach1", P["approach1"]["joints"], 0.05)
print("close", c.gripper_move(0.0, 40.0)); time.sleep(1.5); g = c.gripper_state(); print("grip", g)
assert g.get("grip_detected"), g
mv("pull_out", P["pull_out"]["joints"], 0.05); mv("lift_up", P["lift_up"]["joints"], 0.1)
for i, q in enumerate(vias):
    mv(f"via {i}", q, 0.15)
mv("lin_pre_insert", P["lin_pre_insert"]["joints"], 0.05); time.sleep(1.5)
st = api(); assert st["carry"] is not None and st["contact"]["force_n"] == [0.0, 0.0, 0.0], st
out = {}
if INJ:
    g = correct.joint_delta_for_tool_delta(P["lin_pre_insert"]["joints"], INJ[0], INJ[1], 0.0, 0.0, tcp_taught=P["lin_pre_insert"]["tcp_pose"],
                                           kind="offset", fk=correct.default_fk())
    assert g["ok"], g["reasons"]
    mv("lin_pre_insert + inject", g["q_target"], 0.02); time.sleep(1.5)
    b, meta = fr.fresh_jpeg("cam2", min_new=3); INJ[2].write_bytes(b); out["inject"] = {"mm": INJ[:2], "file": str(INJ[2]), **meta}
    mv("lin_pre_insert", P["lin_pre_insert"]["joints"], 0.02)
else:
    for cam in ("cam2", "cam1"):
        b, meta = fr.fresh_jpeg(cam, min_new=3); (GOALS / f"lin_pre_insert_{cam}.jpg").write_bytes(b); out[cam] = meta
out["state"] = {"carry": st["carry"], "tcp": st["tcp_base"], "contact": st["contact"]}
for i, q in reversed(list(enumerate(vias))):
    mv(f"via {i}", q, 0.15)
mv("lift_up", P["lift_up"]["joints"], 0.1); mv("pull_out", P["pull_out"]["joints"], 0.05); mv("approach1", P["approach1"]["joints"], 0.03)
print("open", c.gripper_move(0.1, 20)); time.sleep(1.5); mv("hover", P["pre_connector1"]["joints"], 0.1)
print("reset_plug", api("reset_plug")); time.sleep(3); print("after", api()["carry"], api()["plugs"]["ParkedSFP"])
print(json.dumps(out, default=str)); print("PORT GOAL DONE")
