#!/usr/bin/env python3
"""SimCell only, between rounds: recover/enable when needed, open the gripper (else the sim carry re-attaches the plug at once), move to
the hover when the arm is low (TCP z < 0.2 m), then GET /api/reset_plug (both plugs back into their holders)."""
import json, os, pathlib, sys, time, urllib.request
assert os.environ.get("VISION_BACKEND") == "sim"
TASK = pathlib.Path(__file__).resolve().parents[6]
sys.path[:0] = [str(TASK / "code/vision/adaptive"), str(TASK / "code/vision"), str(TASK / "code/cell/forgisx-cell-api")]
import backend, common as C  # noqa: E402
assert backend.is_sim() and "CELL_TOKEN" not in os.environ
api = lambda p: urllib.request.urlopen(backend.stream_url() + "/api/" + p, timeout=30).read().decode()  # noqa: E731
assert json.loads(api("state")).get("controller") != "program", "sim_server is playing a program"
c = backend.cell(timeout_s=120)
s = c.state()
if s["mode"] != "ready":
    print("recover", c.recover()); time.sleep(1); print("enable", c.enable(True)); time.sleep(1)
print("gripper open", c.gripper_move(0.1, 20)); time.sleep(1)
if c.state()["tcp_pose"][2] < 0.2:
    print("to hover", c.move_j(C.taught_poses(os.environ.get("SIM_RESET_PROGRAM") or C.PROGRAM)[C.HOVER]["joints"], speed=0.1))   # the run's program
print("reset_plug", api("reset_plug")); time.sleep(3)
st = json.loads(api("state")); print("carry", st.get("carry"), "plugs", st.get("plugs"))
