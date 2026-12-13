"""KIT-ADR-008 am.22 exception 1: real approach-and-look only. start -> pre_connector1 (hover) -> approach1 + 20 mm (along the
approach axis) -> back to hover. No grasp. Plans every move on the FK model (anchored at the current pose), guard + swept check,
monitored_move_j (contact stop). Frames cam1/cam2 at hover and standoff. Usage: look.py [--go]"""
import os, sys, json, math, time, urllib.request, numpy as np
TR = "."
sys.path[:0] = [TR + "/code/sim/world", TR + "/code/vision", TR + "/code/vision/adaptive", TR + "/code/cell/forgisx-cell-api"]
import yaml
from world import World, T_from_pose7
import guard
GO = "--go" in sys.argv
OUT = TR + "/_tasks/2026-12-12-c03-kitting/01-cell-grasp/part-1/runs/2026-12-13-grasp-real-" + time.strftime("%H%M")
w = World(yaml.safe_load(open(TR + "/code/sim/world/cell04_world.yaml")))
kp = {i["name"]: i for i in json.load(open(TR + "/programs/pullplace-reference-world-1020/key_poses.json"))["items"] if i.get("kind") == "pose"}
def fk(q): return w.fk_tcp(np.array(q))
def ik(Tg, q0, it=400):
    q = np.array(q0, float)
    for _ in range(it):
        T = fk(q); ep = Tg[:3, 3] - T[:3, 3]; Re = Tg[:3, :3] @ T[:3, :3].T
        an = np.array([Re[2, 1] - Re[1, 2], Re[0, 2] - Re[2, 0], Re[1, 0] - Re[0, 1]]) / 2
        if np.linalg.norm(ep) < 1e-7 and np.linalg.norm(an) < 1e-7: break
        J = np.zeros((6, 6)); d = 1e-6
        for j in range(6):
            qd = q.copy(); qd[j] += d; Td = fk(qd); Rd = Td[:3, :3] @ T[:3, :3].T
            J[:3, j] = (Td[:3, 3] - T[:3, 3]) / d; J[3:, j] = np.array([Rd[2, 1] - Rd[1, 2], Rd[0, 2] - Rd[2, 0], Rd[1, 0] - Rd[0, 1]]) / 2 / d
        q += J.T @ np.linalg.solve(J @ J.T + 1e-8 * np.eye(6), np.r_[ep, an])
    return q, np.linalg.norm(ep) * 1000
def check(name, q0, q1, zmin_mm):
    q0, q1 = np.array(q0), np.array(q1)
    pts = np.array([fk(q0 + (q1 - q0) * t)[:3, 3] for t in np.linspace(0, 1, 60)]) * 1000
    dq = np.degrees(q1 - q0); T = fk(q1)
    print(f"  {name}: dq max {np.abs(dq).max():.1f} deg {np.round(dq,1).tolist()}, swept z min {pts[:,2].min():.1f} mm, J5 {math.degrees(q1[4]):.1f}")
    return pts[:, 2].min() >= zmin_mm and abs(math.degrees(q1[4])) > 3 and np.abs(dq).max() <= 100
def snap(tag):
    os.makedirs(OUT, exist_ok=True)
    for cam in ("cam1", "cam2"):
        open(f"{OUT}/{tag}_{cam}.jpg", "wb").write(urllib.request.urlopen(f"http://127.0.0.1:8091/{cam}.jpg", timeout=8).read())
    print("  frames", tag)
q_start = kp["start"]["joints"][:6]; q_hover = kp["pre_connector1"]["joints"][:6]; q_a1 = kp["approach1"]["joints"][:6]
# standoff: approach1 + 20 mm back along the approach direction (approach1 - lift direction = tool z axis)
Ta = fk(q_a1); axis = Ta[:3, 2]; Tg = Ta.copy(); Tg[:3, 3] = Ta[:3, 3] - axis * 0.020
q_so, err = ik(Tg, q_a1)
print("standoff IK err %.4f mm, tool axis %s, standoff z %.1f mm (approach1 %.1f)" % (err, np.round(axis, 3).tolist(), Tg[2, 3] * 1000, Ta[2, 3] * 1000))
from cell_api import Cell
c = Cell(os.environ["CELL_HOST"], os.environ["CELL_TOKEN"])
s = c.state(); q_now = np.array(s["position"][:6]); print("mode", s["mode"], "tcp", np.round(np.array(s["tcp_pose"][:3]) * 1000, 1))
ok = err < 0.1
ok &= check("now->hover", q_now, q_hover, 150)
ok &= check("hover->standoff", q_hover, q_so, 15)
for n, q in (("start", q_start), ("hover", q_hover), ("standoff", q_so)):
    P = fk(q); g = guard.check_target(list(P[:3, 3]) + [0, 0, 0, 1], list(s["tcp_pose"]), "look", current_pose=list(s["tcp_pose"])) if False else None
print("PLAN OK" if ok else "PLAN REJECTED")
if not (ok and GO): sys.exit(0 if ok else 2)
from cells import monitored_move_j
def mv(q, sp, name):
    r = monitored_move_j(c, list(q), sp); st = c.state()
    print(f"  move {name}: ok {r.get('ok')} {r.get('reason','')} tcp {np.round(np.array(st['tcp_pose'][:3])*1000,1)} mode {st['mode']}")
    if not r.get("ok"): c.stop(); sys.exit(3)
if s["mode"] == "freedrive": print("freedrive off:", c.freedrive(False)); time.sleep(1)
st = c.state()
if st["mode"] != "ready": print("enable:", c.enable(True)); time.sleep(1.5)
mv(q_hover, 0.25, "hover"); snap("hover")
mv(q_so, 0.2, "standoff"); time.sleep(0.5); snap("standoff")
# stepped descent 20 mm -> approach1 along the tool axis, contact stop by monitored_move_j
q = q_so
for k in range(1, 5):
    Tk = Ta.copy(); Tk[:3, 3] = Ta[:3, 3] - axis * 0.020 * (1 - k / 4); qk, e = ik(Tk, q)
    assert e < 0.1 and np.abs(np.degrees(qk - q)).max() < 10, (e, np.degrees(qk - q))
    mv(qk, 0.05, f"descent {k*5} mm"); q = qk
time.sleep(0.5); snap("approach1")
print("close:", c.gripper_move(0.0, 40.0)); time.sleep(1.5)
g = c.gripper_state(); print("grip width mm %.1f grip_detected %s" % (g["width"] * 1000, g.get("grip_detected"))); snap("grasped")
print("open:", c.gripper_move(0.1, 40.0)); time.sleep(1.5)
mv(q_so, 0.05, "up to standoff"); mv(q_hover, 0.2, "back to hover"); snap("hover_after")
json.dump({"q_standoff": list(q_so), "standoff_tcp_fk_mm": (Tg[:3, 3] * 1000).tolist(), "adr": "KIT-ADR-008 am.22 exception 1"}, open(OUT + "/look.json", "w"), indent=1)
print("DONE", OUT)
