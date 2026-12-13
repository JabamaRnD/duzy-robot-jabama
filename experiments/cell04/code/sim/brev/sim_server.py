"""Cell 04 in Isaac Sim (headless, Brev L40S): our world, our calibrated cameras, program replay, collision report, HTTP.

C12 / KIT-ADR-015. Run with the Isaac Sim venv on the instance:

    OMNI_KIT_ACCEPT_EULA=YES ~/isaacsim-c12/env/bin/python code/sim/brev/sim_server.py            # serve: UDP + HTTP
    ... sim_server.py --play code/sim/brev/programs/run5_side.json --record OUT --quit             # replay -> frames, mp4, report

Scene: code/sim/brev/cell04_base.usda (write_usd_layer.py --no-anim) = Michal's cable_cell.usda + our robot base pose (sim
base, fitted on nominal FK), our home and markers. Michal's files are opened read-only; every edit goes to the session layer.

Arm: the NVIDIA UF850 articulation, joints teleported (kinematic) each frame, physics stepped manually (same pattern as
alfredo's code/twin/isaac_twin.py). Gripper: the two slide drives. Plug carry: when the jaws close near a parked plug, the plug
becomes kinematic and follows the WSG50 housing until the jaws open again (the cable links follow it physically).

Cameras (OpenCV pose and intrinsics from configs/calibration/cell04_cameras.yaml via code/sim/world/cell04_world.yaml):
  cam1     fixed, pinhole, served 960x600 (calibrated at 1920x1200)
  cam2     on link6 (hand-eye T_flange_cam), rational lens model, served 1024x768: rendered pinhole wide, remapped with cv2
  overview Michal's /World/Cell/CellView, 960x600
HTTP (default 127.0.0.1:8092; reach it through an ssh tunnel):
  /                 page: three views, fps, joint state, program buttons
  /cam1.jpg /cam2.jpg /overview.jpg, /cam1.mjpg ...   newest frames
  /stats.json       {"cam1": {"frames": n, "age_ms": a}, ...}   (frames: counter, +1 per render)
  /api/state        joints, gripper width, program, collisions so far
  /api/run?program=run5_side   /api/stop   /api/programs
UDP 127.0.0.1:5570 JSON {"leader": [6 rad], "gripper": m, "t": epoch}: joints from SimCell (sim_gateway); a running program
takes precedence.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import os
import pathlib
import socket
import sys
import threading
import time

HERE = pathlib.Path(__file__).resolve().parent
TASK = HERE.parents[2]
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--scene", default=str(HERE / "cell04_base.usda"))
ap.add_argument("--world", default=str(TASK / "code/sim/world/cell04_world.yaml"))
ap.add_argument("--calib", default=str(TASK / "configs/calibration/cell04_cameras.yaml"))
ap.add_argument("--http", default="127.0.0.1:8092")
ap.add_argument("--udp", default="127.0.0.1:5570")
ap.add_argument("--play", default="", help="program json to play at start")
ap.add_argument("--record", default="", help="directory for frames, mp4 and the collision report of --play")
ap.add_argument("--every", type=int, default=1, help="render every Nth program sample")
ap.add_argument("--quit", action="store_true", help="quit after --play")
ap.add_argument("--fps", type=float, default=5.0, help="idle render rate")
ap.add_argument("--subframes", type=int, default=2)
ap.add_argument("--no-cam2", action="store_true")
ap.add_argument("--no-carry", action="store_true")
args = ap.parse_args()

# ---------------------------------------------------------------- early status page (before Isaac starts: BB sees progress)
T_START = time.time()
PHASE = {"phase": "starting Isaac Sim"}


def kit_log_tail(n=6):
    import glob
    logs = sorted(glob.glob(str(pathlib.Path(sys.prefix) / "lib/python3.12/site-packages/isaacsim/kit/logs/Kit/*/*/kit_*.log")),
                  key=os.path.getmtime)
    if not logs:
        return []
    with open(logs[-1], errors="replace") as fh:
        lines = fh.readlines()[-400:]
    keep = [ln.strip()[:220] for ln in lines if ("RtPso" in ln or "[Error]" in ln or "compil" in ln.lower())]
    return keep[-n:] or [ln.strip()[:220] for ln in lines[-n:]]


def start_status_server(addr):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class S(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            body = {"phase": PHASE["phase"], "elapsed_s": round(time.time() - T_START), "kit_log": kit_log_tail()}
            if self.path.startswith("/status.json") or self.path.startswith("/stats.json") or self.path.startswith("/api/"):
                data, ctype = json.dumps(body).encode(), "application/json"
            else:
                rows = "".join(f"<div>{html.escape(x)}</div>" for x in body["kit_log"])
                data = (f"<html><head><meta http-equiv='refresh' content='3'><title>Isaac Sim starting</title></head>"
                        f"<body style='background:#15171a;color:#dde;font:14px system-ui;padding:20px'><h2>Cell 04 Isaac Sim: {html.escape(body['phase'])}</h2>"
                        f"<p>elapsed {body['elapsed_s']} s. The first start compiles the RTX shaders (several minutes); later starts use the cache."
                        f" This page reloads every 3 s and becomes the live view when the renderer is ready.</p>"
                        f"<pre style='font-size:12px;background:#000;padding:8px'>{rows}</pre></body></html>").encode()
                ctype = "text/html; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

    host, port = addr.rsplit(":", 1)
    srv = ThreadingHTTPServer((host, int(port)), S)
    srv.allow_reuse_address = True
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"[sim] status page on http://{addr}/ (until the renderer is ready)", flush=True)
    return srv


import html  # noqa: E402

STATUS = start_status_server(args.http) if args.http and not args.quit else None

from isaacsim import SimulationApp  # noqa: E402

app = SimulationApp({"headless": True, "width": 960, "height": 600})

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import omni.replicator.core as rep  # noqa: E402
import omni.usd  # noqa: E402
import yaml  # noqa: E402
from omni.physx import get_physx_scene_query_interface, get_physx_simulation_interface  # noqa: E402
from pxr import Gf, PhysicsSchemaTools, Sdf, Usd, UsdGeom, UsdPhysics, UsdUtils  # noqa: E402
from scipy.spatial.transform import Rotation as R  # noqa: E402

sys.path.insert(0, str(TASK / "code/sim/world"))
from world import World, fk_flange  # noqa: E402

ARM = "/World/Cell/UF850/Arm"
HOUSING = "/World/Cell/UF850/WSG50"
SLIDES = ("LeftSlide", "RightSlide")
CV_TO_USD = np.diag([1.0, -1.0, -1.0, 1.0])  # OpenCV camera axes -> USD camera axes (both ways)
PLUGS = ("/World/Station/Baseplate/ParkedSFP", "/World/Station/Baseplate/ParkedSC")


def log(*a):
    print("[sim]", *a, flush=True)


# ---------------------------------------------------------------- stage
PHASE["phase"] = "opening the scene"
ctx = omni.usd.get_context()
if not ctx.open_stage(str(pathlib.Path(args.scene).resolve())):
    raise SystemExit(f"cannot open {args.scene}")
while ctx.get_stage_loading_status()[2] > 0:
    app.update()
stage = ctx.get_stage()
stage.SetEditTarget(stage.GetSessionLayer())
log("opened", args.scene)
w = World.load(args.world)
calib = yaml.safe_load(open(args.calib))


def mat_of(xyz, quat_xyzw):
    m = np.eye(4)
    m[:3, :3] = R.from_quat(quat_xyzw).as_matrix()
    m[:3, 3] = xyz
    return m


def gfm(m):
    return Gf.Matrix4d(*[float(v) for v in np.asarray(m).T.ravel()])  # USD row-vector convention


def add_camera(path, T_parent_cv, fx, width, height):
    """A USD camera at an OpenCV pose (parent frame), pinhole with this fx at this size."""
    cam = UsdGeom.Camera.Define(stage, path)
    xf = UsdGeom.Xformable(cam)
    xf.ClearXformOpOrder()
    xf.AddTransformOp().Set(gfm(T_parent_cv @ CV_TO_USD))
    aperture = 20.955
    cam.CreateHorizontalApertureAttr(aperture)
    cam.CreateVerticalApertureAttr(aperture * height / width)
    cam.CreateFocalLengthAttr(fx * aperture / width)
    cam.CreateClippingRangeAttr(Gf.Vec2f(0.01, 20.0))
    return path


# cam1: fixed, in the board frame (= /World)
K1 = np.array(calib["cam1"]["K"], float)
s1 = 960.0 / calib["cam1"]["size"][0]
add_camera("/World/SimWorld/Cam1", w.T("board", "cam1"), K1[0, 0] * s1, 960, 600)
# cam2: on link6; T_flange_cam from the hand-eye calibration; rendered pinhole wide, remapped to the rational model
he = calib["cam2"]["hand_eye"]["T_flange_cam"]
T_l6_cam2 = mat_of(he["xyz"], he["quat_xyzw"])
K2 = np.array(calib["cam2"]["K"], float) * np.array([[0.5], [0.5], [1.0]])  # 2048x1536 -> 1024x768
D2 = np.array(calib["cam2"]["D"], float)
RW, RH, RF = 1600, 1200, 420.0  # wide pinhole render: +-62 deg horizontal
add_camera(ARM + "/link6/SimCam2", T_l6_cam2, RF, RW, RH)
# remap: for each pixel of the 1024x768 rational image, its ray -> pixel of the pinhole render
uu, vv = np.meshgrid(np.arange(1024, dtype=np.float32), np.arange(768, dtype=np.float32))
und = cv2.undistortPoints(np.stack([uu.ravel(), vv.ravel()], 1).reshape(-1, 1, 2), K2, D2).reshape(-1, 2)
MAPX = (und[:, 0] * RF + RW / 2).reshape(768, 1024).astype(np.float32)
MAPY = (und[:, 1] * RF + RH / 2).reshape(768, 1024).astype(np.float32)
log(f"cam1 fx {K1[0, 0] * s1:.1f} px at 960x600; cam2 rational -> remap from {RW}x{RH} f={RF}")

# ---------------------------------------------------------------- physics (manual stepping, CPU dynamics)
for p in stage.Traverse():
    if p.GetAttribute("physxScene:enableGPUDynamics"):
        p.GetAttribute("physxScene:enableGPUDynamics").Set(False)
        p.GetAttribute("physxScene:broadphaseType").Set("MBP")
sim = get_physx_simulation_interface()
stage_id = UsdUtils.StageCache.Get().GetId(stage).ToLongInt()
if stage_id < 0:
    stage_id = UsdUtils.StageCache.Get().Insert(stage).ToLongInt()
sim.attach_stage(stage_id)
DT = 1.0 / 240.0
sim_time = 0.0


def step(n=1):
    global sim_time
    for _ in range(n):
        sim.simulate(DT, sim_time)
        sim.fetch_results()
        sim_time += DT


step(1)
import omni.physics.tensors as tensors  # noqa: E402

view = tensors.create_simulation_view("numpy", stage_id)
arm = view.create_articulation_view(ARM + "/*")
if arm.count != 1:
    arm = view.create_articulation_view(ARM)
names = list(arm.shared_metatype.dof_names)
arm_idx = np.array([names.index(f"joint{i}") for i in range(1, 7)])
slide_idx = [names.index(s) if s in names else None for s in SLIDES]
ONE = np.array([0], dtype=np.int32)
q_full = arm.get_dof_positions().copy()
log("articulation DOFs:", names)


def apply_arm(q, width):
    t = q_full.copy()
    t[0, arm_idx] = q
    for i, s in zip(slide_idx, (-0.5, 0.5)):
        if i is not None:
            t[0, i] = s * float(np.clip(width, 0.0, 0.11))
    if None in slide_idx:
        for name, s in zip(SLIDES, (-0.5, 0.5)):
            UsdPhysics.DriveAPI.Get(stage.GetPrimAtPath(f"/World/Cell/UF850/{name}"), "linear").GetTargetPositionAttr().Set(
                s * float(np.clip(width, 0.0, 0.11)))
    q_full[:] = t
    arm.set_dof_positions(t, ONE)
    arm.set_dof_position_targets(t, ONE)
    arm.set_dof_velocities(np.zeros_like(t), ONE)


xcache = UsdGeom.XformCache()


def world_of(path):
    xcache.Clear()
    return np.array(xcache.GetLocalToWorldTransform(stage.GetPrimAtPath(path))).T


def set_world(path, m):
    prim = stage.GetPrimAtPath(path)
    xcache.Clear()
    parent = np.array(xcache.GetLocalToWorldTransform(prim.GetParent())).T
    local = np.linalg.inv(parent) @ m
    xf = UsdGeom.Xformable(prim)
    ops = {op.GetOpName(): op for op in xf.GetOrderedXformOps()}
    t, o = ops.get("xformOp:translate"), ops.get("xformOp:orient")
    t.Set((Gf.Vec3f if t.GetPrecision() == Usd.XformOp.PrecisionFloat else Gf.Vec3d)(*local[:3, 3]))
    x, y, z, qw = R.from_matrix(local[:3, :3]).as_quat()
    o.Set((Gf.Quatf if o.GetPrecision() == Usd.XformOp.PrecisionFloat else Gf.Quatd)(float(qw), float(x), float(y), float(z)))


# ---------------------------------------------------------------- plug carry
class Carry:
    def __init__(self):
        self.plug, self.rel = None, None

    def update(self, width):
        if args.no_carry:
            return
        H = world_of(HOUSING)
        if self.plug is None and width < 0.03:
            best = min(PLUGS, key=lambda p: np.linalg.norm(world_of(p)[:3, 3] - H[:3, 3]))
            d = np.linalg.norm(world_of(best)[:3, 3] - H[:3, 3])
            if d < 0.20:  # housing origin is ~0.1 m above the fingertips
                self.plug, self.rel = best, np.linalg.inv(H) @ world_of(best)
                UsdPhysics.RigidBodyAPI(stage.GetPrimAtPath(best)).CreateKinematicEnabledAttr(True)
                log(f"carry: {best} attached (housing distance {d * 1000:.0f} mm)")
        elif self.plug is not None and width > 0.02 + 0.0:
            if width > (self.width_at_grip or 0) + 0.008:
                UsdPhysics.RigidBodyAPI(stage.GetPrimAtPath(self.plug)).CreateKinematicEnabledAttr(False)
                log(f"carry: {self.plug} released")
                self.plug = None
        if self.plug is not None:
            set_world(self.plug, H @ self.rel)
        if self.plug is not None and getattr(self, "width_at_grip", None) is None:
            self.width_at_grip = width
        if self.plug is None:
            self.width_at_grip = None

    width_at_grip = None


carry = Carry()

# ---------------------------------------------------------------- collision report (scene queries on the gripper and wrist)
sq = get_physx_scene_query_interface()
PROBES = []
for root in (HOUSING, "/World/Cell/UF850/LeftJaw", "/World/Cell/UF850/RightJaw", ARM + "/link6", ARM + "/link5"):
    for p in Usd.PrimRange(stage.GetPrimAtPath(root)):
        if p.HasAPI(UsdPhysics.CollisionAPI) and (p.IsA(UsdGeom.Mesh) or p.IsA(UsdGeom.Cube)):
            PROBES.append(p)
log(f"collision probes: {len(PROBES)}")
IGNORE = ("/World/Cell/UF850", "/World/Station/Cable")


def collisions():
    hits = set()
    for p in PROBES:
        found = []

        def report(h):
            path = str(h.rigid_body) if getattr(h, "rigid_body", "") else str(h.collision)
            if not path.startswith(IGNORE) and not (carry.plug and path.startswith(carry.plug)):
                found.append(str(h.collision))
            return True
        try:
            if p.IsA(UsdGeom.Mesh):
                a, b = PhysicsSchemaTools.encodeSdfPath(p.GetPath())
                sq.overlap_mesh(a, b, report, False)
            else:
                m = world_of(str(p.GetPath()))
                half = np.linalg.norm(m[:3, :3], axis=0) * 0.5
                rot = R.from_matrix(m[:3, :3] / np.linalg.norm(m[:3, :3], axis=0)).as_quat()
                sq.overlap_box(carb_float3(half), carb_float3(m[:3, 3]), carb_float4(rot), report, False)
        except Exception as e:  # noqa: BLE001
            log("probe failed", p.GetPath(), e)
            PROBES.remove(p)
            continue
        for f in found:
            hits.add((str(p.GetPath()).replace("/World/Cell/UF850/", ""), f.replace("/World/Station/", "")))
    return sorted(hits)


def carb_float3(v):
    import carb
    return carb.Float3(*[float(x) for x in v])


def carb_float4(q):
    import carb
    return carb.Float4(*[float(x) for x in q])


# ---------------------------------------------------------------- rendering
CAMS = {"cam1": ("/World/SimWorld/Cam1", (960, 600)), "overview": ("/World/Cell/CellView", (960, 600))}
if not args.no_cam2:
    CAMS["cam2"] = (ARM + "/link6/SimCam2", (RW, RH))
annot = {}
for name, (path, size) in CAMS.items():
    rp = rep.create.render_product(path, size)
    a = rep.AnnotatorRegistry.get_annotator("rgb")
    a.attach(rp)
    annot[name] = a


class Frames:
    def __init__(self):
        self.jpeg, self.count, self.t = {}, {}, {}
        self.cond = threading.Condition()

    def put(self, name, jpeg):
        with self.cond:
            self.jpeg[name], self.count[name], self.t[name] = jpeg, self.count.get(name, 0) + 1, time.time()
            self.cond.notify_all()

    def wait(self, name, n, timeout=5.0):
        with self.cond:
            self.cond.wait_for(lambda: self.count.get(name, 0) != n, timeout)
            return self.jpeg.get(name), self.count.get(name, 0)


frames = Frames()
render_ms = []


def render():
    t0 = time.perf_counter()
    rep.orchestrator.step(delta_time=0, rt_subframes=args.subframes, pause_timeline=True)
    out = {}
    for name, a in annot.items():
        img = np.asarray(a.get_data())
        if img.ndim != 3:
            continue
        img = np.ascontiguousarray(img[:, :, :3][:, :, ::-1])  # RGB -> BGR
        if name == "cam2":
            img = cv2.remap(img, MAPX, MAPY, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        out[name] = img
        ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
        frames.put(name, jpg.tobytes())
    render_ms.append((time.perf_counter() - t0) * 1000)
    del render_ms[:-50]
    return out


# ---------------------------------------------------------------- programs
PROG_DIR = HERE / "programs"
state = {"q": np.array(w.home_joints), "width": 0.0, "program": None, "k": 0, "n": 0, "label": "", "collisions": [],
         "stop": False, "source": "home"}


def play(path, record=""):
    prog = json.load(open(path))
    s = prog["samples"][:: max(1, args.every)]
    state.update(program=prog["name"], k=0, n=len(s), stop=False, collisions=[], source="program")
    rec = pathlib.Path(record) if record else None
    writers = {}
    if rec:
        (rec / "frames").mkdir(parents=True, exist_ok=True)
    log(f"play {prog['name']}: {len(s)} samples")
    first_hit = {}
    t0 = time.time()
    for i, x in enumerate(s):
        if state["stop"]:
            log("stopped at", i)
            break
        state.update(k=i, q=np.array(x["joints_rad"]), width=float(x["gripper_width_m"]), label=x.get("label", ""))
        apply_arm(state["q"], state["width"])
        step(2)
        carry.update(state["width"])
        step(1)
        hits = collisions()
        for h in hits:
            if h not in first_hit:
                first_hit[h] = {"k": x["k"], "label": x.get("label", ""), "joints_rad": x["joints_rad"]}
                log(f"COLLISION k={x['k']} {x.get('label', '')}: {h[0]} x {h[1]}")
        state["collisions"] = [{"probe": a, "object": b, **v} for (a, b), v in first_hit.items()]
        imgs = render()
        if rec:
            for name, img in imgs.items():
                if name not in writers:
                    import imageio.v2 as iio
                    writers[name] = iio.get_writer(str(rec / f"{prog['name']}_{name}.mp4"), fps=prog.get("rate_hz", 10) / max(1, args.every),
                                                   codec="libx264", quality=7, macro_block_size=8)
                lab = img.copy()
                cv2.putText(lab, f"{prog['name']} k={x['k']} {x.get('label', '')}", (12, 28), 0, 0.7, (0, 255, 255), 2)
                writers[name].append_data(lab[:, :, ::-1])
            if i % 20 == 0 or x.get("label", "").split(" ")[0] in ("grasp1", "lin_insert_deep", "lin_pre_insert"):
                for name, img in imgs.items():
                    cv2.imwrite(str(rec / "frames" / f"{x['k']:05d}_{name}.jpg"), img)
        if i % 100 == 0:
            log(f"  {i}/{len(s)} {x.get('label', '')} render {np.mean(render_ms):.0f} ms")
    for wtr in writers.values():
        wtr.close()
    rep_ = {"program": prog["name"], "samples_played": state["k"] + 1, "of": len(s), "seconds": round(time.time() - t0, 1),
            "collisions_first_contact": state["collisions"], "carry_plug": carry.plug, "render_ms_mean": round(float(np.mean(render_ms)), 1)}
    if rec:
        json.dump(rep_, open(rec / f"{prog['name']}_report.json", "w"), indent=1)
    log("report:", json.dumps(rep_)[:600])
    state.update(program=None, source="home" if state["source"] == "program" else state["source"])
    return rep_


# ---------------------------------------------------------------- HTTP
PAGE = (HERE / "sim_page.html").read_text() if (HERE / "sim_page.html").exists() else "<html><body>sim_page.html missing</body></html>"
queue = []


def serve_http(addr):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import parse_qs, urlparse

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, ctype, body):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            u = urlparse(self.path)
            p, q = u.path, parse_qs(u.query)
            if p in ("/", "/index.html"):
                return self.send(200, "text/html; charset=utf-8", PAGE.encode())
            if p.endswith(".jpg") and p[1:-4] in CAMS:
                j = frames.jpeg.get(p[1:-4])
                return self.send(200, "image/jpeg", j) if j else self.send(503, "text/plain", b"no frame yet")
            if p.endswith(".mjpg") and p[1:-5] in CAMS:
                name = p[1:-5]
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.end_headers()
                n = -1
                try:
                    while True:
                        j, n = frames.wait(name, n)
                        if j:
                            self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(j)).encode() + b"\r\n\r\n" + j + b"\r\n")
                except (BrokenPipeError, ConnectionResetError):
                    return
            if p == "/stats.json":
                now = time.time()
                body = {n: {"frames": frames.count.get(n, 0), "age_ms": int((now - frames.t[n]) * 1000) if n in frames.t else None} for n in CAMS}
                body["render_ms"] = round(float(np.mean(render_ms)), 1) if render_ms else None
                return self.send(200, "application/json", json.dumps(body).encode())
            if p == "/api/state":
                body = {"joints_rad": [round(float(v), 5) for v in state["q"]], "joints_deg": [round(math.degrees(v), 2) for v in state["q"]],
                        "gripper_width_m": round(state["width"], 4), "program": state["program"], "k": state["k"], "n": state["n"],
                        "label": state["label"], "source": state["source"], "carry": carry.plug, "collisions": state["collisions"],
                        "tcp_base": [round(float(v), 4) for v in (fk_flange(state["q"]) @ w.tcp_offset)[:3, 3]]}
                return self.send(200, "application/json", json.dumps(body).encode())
            if p == "/api/programs":
                return self.send(200, "application/json", json.dumps(sorted(f.stem for f in PROG_DIR.glob("*.json"))).encode())
            if p == "/api/run":
                name = q.get("program", [""])[0]
                f = PROG_DIR / f"{pathlib.Path(name).name}.json"
                if not f.exists():
                    return self.send(404, "application/json", json.dumps({"error": f"no program {name}"}).encode())
                rec = ""
                if q.get("record", ["0"])[0] == "1":
                    rec = str(pathlib.Path.home() / "isaacsim-c12/runs" / (time.strftime("%Y%m%d-%H%M%S") + "_" + f.stem))
                queue.append((str(f), rec))
                return self.send(200, "application/json", json.dumps({"queued": name}).encode())
            if p == "/api/stop":
                state["stop"] = True
                return self.send(200, "application/json", b'{"stopping": true}')
            return self.send(404, "text/plain", b"not found")

    host, port = addr.rsplit(":", 1)
    srv = ThreadingHTTPServer((host, int(port)), H)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    log(f"HTTP on http://{addr}/")


class Inbox:
    def __init__(self, addr):
        h, p = addr.rsplit(":", 1)
        self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.s.bind((h, int(p)))
        self.s.setblocking(False)
        self.new = False

    def poll(self):
        while True:
            try:
                data, _ = self.s.recvfrom(65536)
            except (BlockingIOError, InterruptedError):
                return
            try:
                m = json.loads(data)
                if m.get("leader") is not None and len(m["leader"]) >= 6:
                    state["q"] = np.array(m["leader"][:6], float)
                    state["source"] = "simcell"
                    self.new = True
                if m.get("gripper") is not None:
                    state["width"] = float(m["gripper"])
                    self.new = True
            except (ValueError, TypeError):
                pass


# ---------------------------------------------------------------- main loop
try:
    apply_arm(state["q"], 0.0)
    step(10)
    PHASE["phase"] = "renderer warm-up (RTX shader compile on the first start)"
    for _ in range(30):  # renderer warm-up
        imgs = render()
        if imgs and all(i.std() > 3 for i in imgs.values()):
            break
    log("warm-up done; render", f"{np.mean(render_ms):.0f} ms")
    if args.record:
        pathlib.Path(args.record).mkdir(parents=True, exist_ok=True)
        for name, img in render().items():
            cv2.imwrite(str(pathlib.Path(args.record) / f"home_{name}.jpg"), img)
    if args.play:
        play(args.play, args.record)
        if args.quit:
            raise SystemExit(0)
    if STATUS is not None:
        STATUS.shutdown()
        STATUS.server_close()
    PHASE["phase"] = "ready"
    serve_http(args.http)
    inbox = Inbox(args.udp)
    log("listening UDP", args.udp)
    next_render = 0.0
    while app.is_running():
        if queue:
            play(*queue.pop(0))
            continue
        inbox.poll()
        now = time.time()
        if inbox.new or now >= next_render:
            apply_arm(state["q"], state["width"])
            step(2)
            carry.update(state["width"])
            render()
            inbox.new = False
            next_render = now + 1.0 / args.fps
        else:
            time.sleep(0.005)
finally:
    app.close()
