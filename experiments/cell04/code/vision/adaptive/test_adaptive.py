"""Offline tests of code/vision/adaptive (no robot, no network): ~/venvs/sim/bin/python -m pytest code/vision/adaptive/test_adaptive.py -q

FakeCell (cells.py) moves joints instantly; the fake estimator answers the tool-frame correction from the pose the cell is at to a "true" plug
pose (taught approach1 displaced by TRUE), so the residual loop, the prior and the C1 labels can be checked against a known answer.
"""
from __future__ import annotations

import json
import math
import pathlib
import sys

import numpy as np
import pytest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import common as C  # noqa: E402
import correct  # noqa: E402
import learnlog  # noqa: E402
import rounds as R  # noqa: E402
from cells import FakeCell  # noqa: E402
from checks import NoVLM, OpCheck, combine  # noqa: E402
from prior import Prior, record_failure  # noqa: E402

TAUGHT = C.taught_poses()
A = TAUGHT[C.LOOK]


def fk():
    return correct.default_fk()


# ---------------------------------------------------------------- correct.py
@pytest.mark.parametrize("d", [(1, 0, 0, 0), (0, 2, 0, 0), (0, 0, 3, 0), (0, 0, 0, 3), (3, -2, 1, 2), (-4, 4, -2, -3)])
def test_fk_round_trip_within_0_2_mm(d):
    p = correct.joint_delta_for_tool_delta(A["joints"], *d, tcp_taught=A["tcp_pose"], tcp_current=A["tcp_pose"])
    assert p["ok"], p["reasons"]
    assert p["pred_err_mm"] <= 0.2 and p["pred_err_deg"] <= 0.2
    D = C.inv(fk()(np.array(A["joints"]))) @ fk()(np.array(p["q_target"]))
    got = C.delta_of_T(D)
    for k, v in zip(("dx_mm", "dy_mm", "dz_mm", "dyaw_deg"), d):
        assert abs(got[k] - v) < 0.2
    assert got["tilt_deg"] < 0.2


def test_total_clamp_8_mm_and_yaw():
    p = correct.joint_delta_for_tool_delta(A["joints"], 10, 10, 0, 9, tcp_taught=A["tcp_pose"])
    assert p["clamped"]
    t = math.hypot(p["used"]["dx_mm"], p["used"]["dy_mm"])
    assert t == pytest.approx(8.0, abs=1e-6)
    assert p["used"]["dyaw_deg"] == pytest.approx(correct.MAX_TOTAL_DEG)
    assert p["used"]["dx_mm"] == pytest.approx(p["used"]["dy_mm"])  # direction kept


def test_step_clamp_3_mm_3_deg():
    new, step, hit = correct.step_toward({"dx_mm": 0, "dy_mm": 0, "dz_mm": 0, "dyaw_deg": 0},
                                         {"dx_mm": 6, "dy_mm": 0, "dz_mm": 0, "dyaw_deg": -5})
    assert hit and step["dx_mm"] == pytest.approx(3.0) and step["dyaw_deg"] == pytest.approx(-3.0)
    assert new["dx_mm"] == pytest.approx(3.0)


def test_guard_reject_outside_box():
    tcp = list(A["tcp_pose"])
    tcp[2] -= 0.040  # a taught pose shifted 40 mm down: the box floor and the 30 mm limit reject it
    p = correct.joint_delta_for_tool_delta(A["joints"], 0, 0, 0, 0, tcp_taught=tcp)
    assert p["ok"] is False and any("workspace box" in r for r in p["reasons"])
    q = correct.joint_delta_for_tool_delta(A["joints"], 0, 0, 0, 0, tcp_taught=A["tcp_pose"], tcp_current=tcp)
    assert q["ok"] is False and any("current pose" in r for r in q["reasons"])


def test_transfer_keeps_rigid_position_and_yaw():
    p = correct.joint_delta_for_tool_delta(A["joints"], 2, 1, 0, 2, tcp_taught=A["tcp_pose"])
    L = correct.base_displacement(A["tcp_pose"], p["target_tcp"])
    for name in (C.PULL, C.LIFT, "grasp1"):
        t = correct.transfer_plan(TAUGHT[name]["joints"], TAUGHT[name]["tcp_pose"], L, 2.0)
        assert t["ok"], (name, t["reasons"])
        want = (L @ np.r_[TAUGHT[name]["tcp_pose"][:3], 1.0])[:3]
        assert np.linalg.norm(np.array(t["target_tcp"][:3]) - want) * 1000 < 0.01
    g = correct.transfer_plan(TAUGHT["grasp1"]["joints"], TAUGHT["grasp1"]["tcp_pose"], L, 2.0)
    assert np.allclose(g["q_target"], p["q_target"], atol=1e-4)  # grasp1 and approach1 are taught 0.01 mm apart


# ---------------------------------------------------------------- prior.py / learnlog.py
def test_prior_update_success_and_failure(tmp_path):
    p = Prior.load(tmp_path / "prior.json")
    assert p.start_correction() == {k: 0.0 for k in ("dx_mm", "dy_mm", "dz_mm", "dyaw_deg")}
    p.update_success({"dx_mm": 2.0, "dy_mm": -1.0, "dz_mm": 0.0, "dyaw_deg": 1.0})
    p.save()
    q = Prior.load(tmp_path / "prior.json")
    assert q.n == 1 and q.mean["dx_mm"] == 2.0 and q.start_correction()["dx_mm"] == pytest.approx(2.0 * 0.25)
    for _ in range(9):
        q.update_success({"dx_mm": 2.0, "dy_mm": -1.0, "dz_mm": 0.0, "dyaw_deg": 1.0})
    assert q.confidence > 0.75 and q.start_correction()["dx_mm"] == pytest.approx(2.0 * q.confidence)
    before = json.dumps(q.to_dict(), sort_keys=True)
    record_failure(tmp_path / "failures.jsonl", {"round_id": "x", "reason": "test"})
    assert json.dumps(q.to_dict(), sort_keys=True) == before
    assert len((tmp_path / "failures.jsonl").read_text().splitlines()) == 1


def test_c1_label_is_per_look():
    look_tcp = C.pose_from_T(C.T_from_pose(A["tcp_pose"]) @ C.tool_delta_T(1.0, 0, 0, 0))
    succ = C.pose_from_T(C.T_from_pose(A["tcp_pose"]) @ C.tool_delta_T(3.0, 0, 0, 0))
    s = learnlog.look_labels([{"cam2": "a.jpg", "tcp_pose": look_tcp}], succ)
    assert s[0]["label"]["dx_mm"] == pytest.approx(2.0, abs=1e-6)


# ---------------------------------------------------------------- the round with fakes
class FakeEstimator:
    name, ref, goal_path, notes, calibrated = "fake", "taught", "goal.jpg", [], True
    goal = np.zeros((768, 1024, 3), np.uint8)

    def __init__(self, cell, true, noise=0.0, none_first=0):
        self.cell, self.true, self.noise, self.none_first, self.calls = cell, true, noise, none_first, 0

    def estimate(self, img):
        self.calls += 1
        if self.calls <= self.none_first:
            return None
        target = C.pose_from_T(C.T_from_pose(A["tcp_pose"]) @ C.tool_delta_T(**self.true))
        c = C.correction_between(self.cell.state()["tcp_pose"], target)
        return {**{k: c[k] for k in ("dx_mm", "dy_mm", "dz_mm", "dyaw_deg")}, "conf": 0.9, "info": {"method": "fake"}}


class FakeFrames:
    def __init__(self, cell):
        self.cell, self.tags = cell, []

    def grab(self, tag):
        self.tags.append(tag)
        s = self.cell.state()
        return {"tag": tag, "cam1": None, "cam2": f"{tag}.jpg", "cam2_bgr": np.zeros((4, 4, 3), np.uint8), "tcp_pose": s["tcp_pose"]}


@pytest.fixture(autouse=True)
def _seated(monkeypatch):
    """the fake frames are blank: the release check sees a seated plug unless a test says otherwise"""
    import align
    monkeypatch.setattr(align, "seated_strip", lambda cur, ref=None: {"seated": True, "strip_diff": 0.0})


def make_round(tmp_path, true, prior=None, **kw):
    cell = FakeCell(TAUGHT, fk(), start=C.HOVER, **{k: v for k, v in kw.items() if k in ("close_width", "close_detect")})
    est = FakeEstimator(cell, true, none_first=kw.get("none_first", 0))
    cfg = {"dry_run": False, "set": tmp_path / "set", "ops_path": tmp_path / "ops.jsonl", "aligner": kw.get("aligner")}
    (tmp_path / "set").mkdir(exist_ok=True)
    r = R.Round(cell, FakeFrames(cell), est, NoVLM(), None, prior or Prior.load(tmp_path / "prior.json"), cfg, log=lambda *a: None,
                fk=fk(), taught=TAUGHT, sleep=lambda s: None)
    r.clear = lambda seg: None
    return r, cell, est


def test_full_round_converges_and_logs(tmp_path):
    true = {"dx_mm": 2.5, "dy_mm": -1.5, "dz_mm": 0.0, "dyaw_deg": 1.0}
    r, cell, est = make_round(tmp_path, true)
    rec = r.run(1)
    assert rec["outcome"] == "success", rec["reason"]
    assert 1 <= len(rec["corrections"]) <= 3
    assert R.tnorm(rec["looks"][-1]["residual"]) <= R.CONVERGE_MM
    for k in ("dx_mm", "dy_mm", "dyaw_deg"):
        assert rec["total"][k] == pytest.approx(true[k], abs=0.3)
    assert [o["op"] for o in rec["ops"]] == ["before_round", "after_approach", "after_grasp", "after_grasp_pull", "putback_align",
                                             "putback_seat", "putback_release", "after_put_back"]
    assert all(o["decision"] == "proceed" for o in rec["ops"])
    assert rec["c1_samples"] and rec["c1_samples"][0]["label"]["dx_mm"] == pytest.approx(true["dx_mm"], abs=0.3)
    assert all(e[0] != "stop" for e in cell.events)
    # moves after the correction never go to the taught approach / grasp joints
    tq = np.array(A["joints"])
    after_grasp = [e for e in cell.events if e[0] == "move_j"][-6:]
    assert all(not np.allclose(e[1], tq, atol=1e-6) for e in after_grasp)
    paths = {"root": tmp_path, "rounds": tmp_path / "rounds.jsonl", "prior": tmp_path / "prior.json", "failures": tmp_path / "failures.jsonl"}
    R.finish_round(rec, r.prior, paths, dry=False)
    line = json.loads((tmp_path / "rounds.jsonl").read_text().splitlines()[0])
    assert line["outcome"] == "success" and "c1_samples" in line and "_grasp_plan" not in line
    p = Prior.load(tmp_path / "prior.json")
    assert p.n == 1 and p.mean["dx_mm"] == pytest.approx(true["dx_mm"], abs=0.3)


def test_prior_shrinks_the_first_residual(tmp_path):
    true = {"dx_mm": 3.0, "dy_mm": 2.0, "dz_mm": 0.0, "dyaw_deg": 0.0}
    paths = {"root": tmp_path, "rounds": tmp_path / "rounds.jsonl", "prior": tmp_path / "prior.json", "failures": tmp_path / "failures.jsonl"}
    first = []
    prior = Prior.load(paths["prior"])
    for k in range(1, 5):
        r, _, _ = make_round(tmp_path, true, prior=prior)
        rec = r.run(k)
        assert rec["outcome"] == "success"
        first.append(R.tnorm(rec["looks"][0]["residual"]))
        R.finish_round(rec, prior, paths, dry=False)
    assert first[-1] < first[0] * 0.6  # start = mean x n / (n + 3): 0.5 of the way after three rounds


def test_guard_reject_stops_the_round(tmp_path):
    true = {"dx_mm": 0.0, "dy_mm": 0.0, "dz_mm": 0.0, "dyaw_deg": 0.0}
    r, cell, _ = make_round(tmp_path, true)
    orig = r.plan_total

    def bad(total, kind="correction", from_here=True, pose=C.LOOK):
        p = orig(total, kind, from_here, pose)
        if pose == C.LOOK and not from_here:
            tcp = list(p["target_tcp"])
            tcp[2] -= 0.1
            import guard
            p["guard"] = guard.check_target(tcp, A["tcp_pose"], "correction")
            p["ok"], p["reasons"] = False, ["guard: " + x for x in p["guard"].reasons]
        return p
    r.plan_total = bad
    r.dry = True  # do not write to the real reject log
    rec = r.run(1)
    assert rec["outcome"] == "hard_fail" and "plan not OK" in rec["reason"]
    assert ("stop",) not in cell.events  # a check that aborts at standstill sends no STOP
    moves = [e for e in cell.events if e[0] == "move_j"]
    assert len(moves) == 1  # only the hover move; the rejected target was never sent


def test_no_estimate_is_a_soft_fail(tmp_path):
    r, cell, _ = make_round(tmp_path, {"dx_mm": 1, "dy_mm": 0, "dz_mm": 0, "dyaw_deg": 0}, none_first=99)
    rec = r.run(1)
    assert rec["outcome"] == "soft_fail"
    assert np.allclose(cell.q, TAUGHT[C.HOVER]["joints"])  # back at the hover


def test_not_held_after_close_is_soft_and_failure_logged(tmp_path):
    r, cell, _ = make_round(tmp_path, {"dx_mm": 0, "dy_mm": 0, "dz_mm": 0, "dyaw_deg": 0}, close_width=0.002, close_detect=False)
    rec = r.run(1)
    assert rec["outcome"] == "soft_fail" and "after_grasp" in rec["reason"]
    paths = {"root": tmp_path, "rounds": tmp_path / "rounds.jsonl", "prior": tmp_path / "prior.json", "failures": tmp_path / "failures.jsonl"}
    R.finish_round(rec, r.prior, paths, dry=False)
    assert not (tmp_path / "prior.json").exists()
    assert (tmp_path / "failures.jsonl").read_text().strip()


def test_move_failure_is_hard(tmp_path):
    r, cell, _ = make_round(tmp_path, {"dx_mm": 0, "dy_mm": 0, "dz_mm": 0, "dyaw_deg": 0})
    cell.fail_next_move = True
    rec = r.run(1)
    assert rec["outcome"] == "hard_fail" and ("stop",) in cell.events


# ---------------------------------------------------------------- put-back alignment (am.9)
class FakeAligner:
    """the holder opening sits at the pull_out pose displaced by OFF; measure() answers the move from where the cell is"""
    available, calibrated, ref2, held = True, True, None, None

    def __init__(self, cell, off):
        self.cell, self.off = cell, off

    def why_unavailable(self):
        return None

    def measure(self, cam2, cam1=None):
        P = TAUGHT[C.PULL]
        target = C.pose_from_T(C.T_from_pose(P["tcp_pose"]) @ C.tool_delta_T(**self.off))
        c = C.correction_between(self.cell.state()["tcp_pose"], target)
        mv = {k: c[k] for k in ("dx_mm", "dy_mm", "dz_mm", "dyaw_deg")}
        mv["dz_mm"] = 0.0
        e = math.hypot(mv["dx_mm"], mv["dy_mm"])
        return {"ok": True, "move": mv, "err_mm": e, "err_deg": abs(mv["dyaw_deg"]), "aligned": e <= 0.5 and abs(mv["dyaw_deg"]) <= 2,
                "d_scene_px": [0, 0], "d_plug_px": [0, 0], "plug_ncc": 0.95}


def test_put_back_aligns_before_the_push(tmp_path):
    r, cell, _ = make_round(tmp_path, {"dx_mm": 0, "dy_mm": 0, "dz_mm": 0, "dyaw_deg": 0})
    r.aligner = FakeAligner(cell, {"dx_mm": 1.5, "dy_mm": -1.0, "dz_mm": 0.0, "dyaw_deg": 0.0})
    rec = r.run(1)
    assert rec["outcome"] == "success", rec["reason"]
    al = rec["putback"]["align"]
    assert len(al) >= 2 and al[-1]["aligned"] and al[-1]["err_mm"] <= 0.5
    seat = np.array(rec["putback"]["seat_target_tcp"][:3])
    want = C.T_from_pose(TAUGHT["grasp1"]["tcp_pose"])[:3, 3]
    assert 1.0 < np.linalg.norm(seat - want) * 1000 < 2.5  # the seat moved with the alignment


def test_put_back_regrasp_when_plug_hangs(tmp_path, monkeypatch):
    import align
    r, cell, _ = make_round(tmp_path, {"dx_mm": 0, "dy_mm": 0, "dz_mm": 0, "dyaw_deg": 0})
    fa = FakeAligner(cell, {"dx_mm": 0, "dy_mm": 0, "dz_mm": 0, "dyaw_deg": 0})
    fa.ref2 = np.zeros((4, 4, 3), np.uint8)
    r.aligner = fa
    seq = iter([False, True])  # first release: not seated (plug came out with the gripper); after the re-grasp: seated
    monkeypatch.setattr(align, "seated_strip", lambda cur, ref=None: {"seated": next(seq, True), "strip_diff": 0.0})
    monkeypatch.setattr(align, "seat_check", lambda tcp, seat, cam2=None, ref=None: {"ok": True, "tcp_dev_mm": 0.0})
    rec = r.run(1)
    assert rec["outcome"] == "success", rec["reason"]
    rel = [o for o in rec["ops"] if o["op"] == "putback_release"]
    assert [o["decision"] for o in rel] == ["retry", "proceed"]
    closes = [e for e in cell.events if e[0] == "gripper_move" and e[1] < 0.05]
    assert len(closes) == 2  # the grasp and the re-grasp


def test_seat_fail_twice_is_hard_and_gripper_stays_closed(tmp_path, monkeypatch):
    import align
    r, cell, _ = make_round(tmp_path, {"dx_mm": 0, "dy_mm": 0, "dz_mm": 0, "dyaw_deg": 0})
    r.aligner = FakeAligner(cell, {"dx_mm": 0, "dy_mm": 0, "dz_mm": 0, "dyaw_deg": 0})
    monkeypatch.setattr(align, "seat_check", lambda tcp, seat, cam2=None, ref=None: {"ok": False, "tcp_dev_mm": 1.2})
    rec = r.run(1)
    assert rec["outcome"] == "hard_fail" and "seat check" in rec["reason"]
    assert cell.width < 0.05  # never opened on an unseated plug


# ---------------------------------------------------------------- checks.py
def test_combine_takes_the_stricter():
    assert combine("proceed", {"decision": "retry"}) == "retry"
    assert combine("abort", {"decision": "proceed"}) == "abort"
    assert combine("proceed", None) == "proceed"
    assert combine("proceed", {"decision": None}) == "proceed"


def test_opcheck_cli_mapping(tmp_path):
    seen = {}

    class P:
        returncode, stdout, stderr = 10, 'x\n{"op": "after_approach", "decision": "retry"}\n', ""

    def run(argv, **kw):
        seen["argv"] = argv
        return P()
    script = tmp_path / "op_check.py"
    script.write_text("")
    oc = OpCheck(tmp_path, script=script, run=run)
    a = oc.check("after_approach", 2, 1, cam2="c.jpg", goal="g.jpg")
    assert a["decision"] == "retry" and a["source"] == "op_check"
    assert seen["argv"][2:4] == ["after_approach", "--set"] and "--cam2" in seen["argv"] and "--goal" in seen["argv"]
    P.returncode, P.stdout = 2, "usage"
    assert oc.check("after_put_back", 1, cam1="a.jpg")["decision"] is None


def test_dry_run_writes_nothing_and_prints_plans(tmp_path, capsys):
    state = tmp_path / "state"
    rc = R.main(["1", "--dry-run", "--no-vlm", "--no-op-check", "--set", str(tmp_path / "set")])
    out = capsys.readouterr().out
    assert rc == 0 and "plan approach1 + prior" in out and "guard OK" in out and "FK pred err" in out
    assert not state.exists()


def test_check_abort_sends_no_stop(tmp_path):
    r, cell, _ = make_round(tmp_path, {"dx_mm": 0, "dy_mm": 0, "dz_mm": 0, "dyaw_deg": 0})
    states = iter([{"state": "FULL"}, {"state": "EMPTY"}])  # start OK, after_put_back aborts at the hover
    r.numeric_holder = lambda f: next(states)
    rec = r.run(1)
    assert rec["outcome"] == "hard_fail" and "after_put_back" in rec["reason"]
    assert ("stop",) not in cell.events and cell.mode == "ready"


def _at_lift_up_holding(cell, total):
    g = correct.joint_delta_for_tool_delta(A["joints"], **{k[:-3] if k != "dyaw_deg" else "dyaw": v for k, v in
                                                          {"dx_mm": total["dx_mm"], "dy_mm": total["dy_mm"], "dz_mm": total["dz_mm"],
                                                           "dyaw_deg": total["dyaw_deg"]}.items()}, tcp_taught=A["tcp_pose"])
    L = correct.base_displacement(A["tcp_pose"], g["target_tcp"])
    lift = correct.transfer_plan(TAUGHT[C.LIFT]["joints"], TAUGHT[C.LIFT]["tcp_pose"], L, total["dyaw_deg"])
    cell.q = np.array(lift["q_target"])
    cell.width, cell.detect, cell.mode = 0.0122, True, "disabled"


def test_resume_putback_recovers_and_puts_back(tmp_path):
    total = {"dx_mm": 0.4, "dy_mm": -0.9, "dz_mm": 0.0, "dyaw_deg": 0.2}
    r, cell, _ = make_round(tmp_path, {"dx_mm": 0, "dy_mm": 0, "dz_mm": 0, "dyaw_deg": 0})
    r.aligner = FakeAligner(cell, {"dx_mm": 0.3, "dy_mm": 0.0, "dz_mm": 0.0, "dyaw_deg": 0.0})
    _at_lift_up_holding(cell, total)
    rec = r.resume_putback(1, total, "test")
    assert rec["outcome"] == "success", rec["reason"]
    assert ("recover",) in cell.events and ("enable", True) in cell.events
    assert [o["op"] for o in rec["ops"]][:2] == ["resume_holding", "putback_align"]
    assert np.allclose(cell.q, TAUGHT[C.HOVER]["joints"]) and cell.width >= 0.05
    assert rec["total"]["dx_mm"] == pytest.approx(0.4, abs=0.05)


def test_resume_refuses_without_plug(tmp_path):
    r, cell, _ = make_round(tmp_path, {"dx_mm": 0, "dy_mm": 0, "dz_mm": 0, "dyaw_deg": 0})
    _at_lift_up_holding(cell, {"dx_mm": 0, "dy_mm": 0, "dz_mm": 0, "dyaw_deg": 0})
    cell.width, cell.detect = 0.0, False
    rec = r.resume_putback(1, {"dx_mm": 0, "dy_mm": 0, "dz_mm": 0, "dyaw_deg": 0}, "test")
    assert rec["outcome"] == "hard_fail" and "REFUSED" in rec["reason"]
    assert not [e for e in cell.events if e[0] == "move_j"]
