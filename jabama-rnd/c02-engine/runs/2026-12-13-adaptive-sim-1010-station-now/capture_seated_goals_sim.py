#!/usr/bin/env python3
"""SimCell only (station-now scene): new-scene cam2 / cam1 goals with the plug SEATED (sim truth 0) at the program's approach1 and pull_out,
jaws open (0.1 m). Path: the program's hover -> approach1 (move_j, the taught approach) -> pull_out -> approach1 -> hover. Writes
code/vision/adaptive/refs_seated_sim/{cam2,cam1}/seated_at_<pose>.jpg (the sim goal of the grasp look and the put-back alignment) and
code/vision/autorun/refs/sim/goals/<program>/<pose>_cam2.jpg. The old-scene files must be archived first (refs_seated_sim/oldscene-0520/).
    VISION_BACKEND=sim ~/venvs/ml/bin/python capture_seated_goals_sim.py TASK PROGRAM"""
import json, os, pathlib, sys, time, urllib.request
assert os.environ.get("VISION_BACKEND") == "sim"
TASK, PROG = pathlib.Path(sys.argv[1]), sys.argv[2]
sys.path[:0] = [str(TASK / "code/vision/adaptive"), str(TASK / "code/vision"), str(TASK / "code/cell/forgisx-cell-api")]
import backend, common as C  # noqa: E402
assert backend.is_sim() and "CELL_TOKEN" not in os.environ
api = lambda p="state": json.loads(urllib.request.urlopen(backend.stream_url() + "/api/" + p, timeout=30).read().decode())  # noqa: E731
c = backend.cell(timeout_s=120); fr = backend.frames()
P = C.taught_poses(PROG)
st = api(); assert st["carry"] is None, st["carry"]
print("open", c.gripper_move(0.1, 20)); time.sleep(1.5)
SEAT = TASK / "code/vision/adaptive/refs_seated_sim"; GOALS = TASK / "code/vision/autorun/refs/sim/goals" / pathlib.Path(PROG).name
for d in (SEAT / "cam2", SEAT / "cam1", GOALS):
    d.mkdir(parents=True, exist_ok=True)
print("hover", c.move_j(P["pre_connector1"]["joints"], speed=0.1))
out = {}
for pose in ("approach1", "pull_out"):
    print(pose, c.move_j(P[pose]["joints"], speed=0.05)); time.sleep(1.5)
    for cam in ("cam2", "cam1"):
        b, meta = fr.fresh_jpeg(cam, min_new=3)
        (SEAT / cam / f"seated_at_{pose}.jpg").write_bytes(b)
        if cam == "cam2":
            (GOALS / f"{pose}_cam2.jpg").write_bytes(b)
        out[f"{pose}_{cam}"] = meta
    st = api(); out[f"{pose}_state"] = {"carry": st["carry"], "SFP": st["plugs"]["ParkedSFP"], "contact": st["contact"], "tcp": st["tcp_base"]}
    assert st["carry"] is None and st["contact"]["force_n"] == [0.0, 0.0, 0.0], st
print("approach1", c.move_j(P["approach1"]["joints"], speed=0.05)); print("hover", c.move_j(P["pre_connector1"]["joints"], speed=0.1))
print(json.dumps(out, default=str)); print("CAPTURE DONE")
