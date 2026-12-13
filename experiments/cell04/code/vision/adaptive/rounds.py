#!/usr/bin/env python3
"""Adaptive pull-out rounds on cell 04 (KIT-ADR-008 am.5 + am.6): look, estimate, correct, act, learn.

    python rounds.py ROUNDS [--estimator goal_image|c1|c2] [--dry-run [--frames cam2.jpg ...] [--cam1 f.jpg]] [--retrain-every 10]

One round (program programs/pullplace-reference-j6short):
  hover pre_connector1 -> stills -> VLM holder question (EMPTY = hard stop) -> open
  -> move_j approach1 + prior correction (correct.py: joints from the differential FK, guard.check_target)
  -> [first live round without a measured cam2 Jacobian and estimator goal_image: four guarded +-2 mm move_j test moves, J saved]
  -> look: stills, estimator answer = residual; |residual| <= 0.5 mm and 0.5 deg -> grasp; else one clamped step (3 mm / 3 deg, total 8 mm /
     6 deg) by move_j and look again, at most 3 corrections; K1 VLM advisory and op_check after_approach on the last look
  -> close -> grip check (+ op_check after_grasp) -> move_j pull_out_corrected, lift_up_corrected (the same correction carried through the FK)
  -> grip check + VLM holder EMPTY (+ op_check after_pull)
  -> put back: move_j pull_out_corrected, grasp_corrected (slow) -> open -> slow joint leave to pull_out_corrected
  -> stills, VLM holder FULL (+ op_check after_putback) -> hover
  -> learnlog line (rounds.jsonl, C1 samples) + prior update (success) or failure log; every N successful rounds retrain.sh in the background.
Replay from approach1 is not used after a correction: it would move to the taught joints first.

Decisions (KIT-ADR-008 am.5): HARD fail (stop the cycle): guard reject, plan not OK, a move that fails or stops, not ready, plug not held after
the pull-out, the holder not EMPTY after the pull-out (VLM FULL while the gripper holds), the holder not FULL after the put-back, holder EMPTY at
the start, a Jacobian measurement that fails. SOFT fail (the round is lost, the arm returns to the hover, the next round runs): no estimate after
3 grabs, residual not under 2 mm after 3 corrections, K1 or op_check abort at the approach, plug not held after closing. Two soft fails in a row
stop the cycle.

--dry-run: a FakeCell (no robot, no cell connection), every planned target printed with its guard result and FK prediction; looks use --frames
(cam2 files, one per look, the last one repeated) or no frame (no estimate: residual 0). Nothing is written to local-only (prior, rounds,
failures, Jacobian); the run folder is a temporary folder. Live: CELL_TOKEN / CELL_HOST in the environment, Cosmos tunnel on 127.0.0.1:8000.
"""
from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import pathlib
import subprocess
import sys
import tempfile
import time

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import common as C  # noqa: E402
import correct  # noqa: E402
import guard  # noqa: E402
import align  # noqa: E402
import learnlog  # noqa: E402
from cells import FakeCell, FileFrames, OpCheckFrames, StreamFrames, monitored_move_j  # noqa: E402
from checks import CosmosVLM, NoVLM, OpCheck, combine  # noqa: E402
from prior import Prior, record_failure  # noqa: E402

CONVERGE_MM, CONVERGE_DEG = 0.5, 0.5
ACCEPT_MM, ACCEPT_DEG = 2.0, 2.0
MAX_CORRECTIONS, MAX_GRABS = 3, 3
GRIP_MIN_M, GRIP_MAX_M = 0.010, 0.014
GRIP_OPEN, GRIP_CLOSE = (0.1, 20.0), (0.0, 40.0)
JOINT_ERR_MAX_DEG = 0.1
SPEED = {"hover": 0.25, "approach": 0.2, "correct": 0.05, "jacobian": 0.03, "pull": 0.1, "lift": 0.1, "putback": 0.1, "seat": 0.05,
         "leave": 0.05}
JAC_STEP_MM = 2.0
MAX_ALIGN_STEPS, MAX_SEAT_TRIES, MAX_REGRASPS = 4, 2, 2
WORKSPACE_CLEAR = C.VISION / "autorun" / "workspace_clear.py"
RUNS = C.TASK / "_tasks/2026-12-12-c03-kitting/01-cell-grasp/part-1/runs"


class HardFail(Exception):
    pass


class SoftFail(Exception):
    pass


def tnorm(d):
    return math.sqrt(sum(float(d.get(k, 0.0)) ** 2 for k in ("dx_mm", "dy_mm", "dz_mm")))


def fmt(d):
    return "(%+.2f, %+.2f, %+.2f) mm yaw %+.2f deg" % tuple(float(d.get(k, 0.0)) for k in ("dx_mm", "dy_mm", "dz_mm", "dyaw_deg"))


def grip_ok(g):
    w = (g or {}).get("width")
    det = (g or {}).get("grip_detected", (g or {}).get("holding"))
    return bool(det) and isinstance(w, (int, float)) and math.isfinite(w) and GRIP_MIN_M <= w <= GRIP_MAX_M


class Round:
    def __init__(self, cell, frames, estimator, vlm, opcheck, prior, cfg, log=print, fk=None, taught=None, sleep=time.sleep):
        self.cell, self.frames, self.est, self.vlm, self.oc, self.prior = cell, frames, estimator, vlm, opcheck, prior
        self.cfg, self.log, self.sleep = cfg, log, sleep
        self.fk = fk or correct.default_fk()
        self.T = taught or C.taught_poses(cfg.get("program", C.PROGRAM))
        self.dry = bool(cfg.get("dry_run"))
        self.aligner = cfg.get("aligner")

    # ---------------------------------------------------------------- records
    def op(self, name, decision, evidence, source="builtin"):
        rec = {"op": name, "decision": decision, "source": source, "evidence": evidence}
        self.rec["ops"].append(rec)
        self.log(f"  op {name}: {decision.upper()} ({source}) {json.dumps(evidence, default=str)[:300]}")
        if self.cfg.get("ops_path"):
            with open(self.cfg["ops_path"], "a") as fh:  # adaptive_ops.jsonl (op_check keeps ops.jsonl)
                fh.write(json.dumps({"t": datetime.datetime.now().isoformat(timespec="seconds"), "round": self.k, **rec}, default=str) + "\n")
        return decision

    @property
    def oc_on(self):
        return self.oc is not None and self.oc.available

    def checked(self, name, builtin, evidence, call=None, regrab=None):
        """the built-in decision combined with op_check's (the stricter wins). call(attempt) -> op_check answer; on "retry" at attempt 1
        regrab() is run (fresh frames) and the check is asked again with attempt 2 (op_check turns an unresolved retry into abort)."""
        d = builtin
        for attempt in (1, 2):
            ans = call(attempt) if (call is not None and self.oc_on) else None
            d = combine(builtin, ans)
            self.op(name, d, {**evidence, "attempt": attempt, "op_check": ans},
                    "builtin+op_check" if ans and ans.get("decision") else "builtin")
            if d == "retry" and attempt == 1 and regrab is not None:
                regrab()
                continue
            return d
        return d

    # ---------------------------------------------------------------- motion
    def move(self, label, q, speed, plan=None):
        if plan is not None:
            self.log("  plan " + correct.describe(label, plan))
            self.rec["plans"].append({"label": label, "used": plan["used"], "dq_deg": plan["dq_deg"], "pred_err_mm": plan["pred_err_mm"],
                                      "pred_err_deg": plan["pred_err_deg"], "target_tcp": plan["target_tcp"], "ok": plan["ok"],
                                      "reasons": plan["reasons"], "guard": plan["guard"]})
            if not plan["ok"]:
                if plan["guard"] is not None and not plan["guard"].ok and not self.dry:
                    guard.report_reject(plan["guard"], "correction", source=f"adaptive {label}", log=self.log)
                raise HardFail(f"{label}: plan not OK: {'; '.join(plan['reasons'])}")
        else:
            self.log(f"  move_j {label} (taught joints) at {speed} rad/s")
        r = monitored_move_j(self.cell, q, speed, sleep=self.sleep)
        self.rec["moves"].append({"label": label, "speed": speed, "q_target": [float(v) for v in q], **{k: r.get(k) for k in (
            "ok", "reason", "q_before", "q_after", "joint_err_deg", "secs")}})
        if not r["ok"]:
            raise HardFail(f"{label}: {r['reason']}")
        if r["joint_err_deg"] > JOINT_ERR_MAX_DEG:
            raise HardFail(f"{label}: joint error {r['joint_err_deg']:.2f} deg > {JOINT_ERR_MAX_DEG} deg after the move")
        return r

    def plan_total(self, total, kind="correction", from_here=True, pose=C.LOOK):
        """joints for the total delta from the taught `pose` (approach1 by default); from_here: the guard also checks the jump from the
        current pose (a correction step); False for a move into the pose from far away (only the distance from the taught pose is checked)"""
        a = self.T[pose]
        cur = self.cell.state()["tcp_pose"] if from_here else None
        return correct.joint_delta_for_tool_delta(a["joints"], total["dx_mm"], total["dy_mm"], total.get("dz_mm", 0.0), total["dyaw_deg"],
                                                  tcp_taught=a["tcp_pose"], tcp_current=cur, kind=kind, fk=self.fk)

    def plan_transfer(self, name, grasp_plan):
        L = correct.base_displacement(self.T[C.LOOK]["tcp_pose"], grasp_plan["target_tcp"])
        return correct.transfer_plan(self.T[name]["joints"], self.T[name]["tcp_pose"], L, grasp_plan["used"]["dyaw_deg"],
                                     tcp_current=None, fk=self.fk)

    def gripper(self, label, wf):
        r = self.cell.gripper_move(*wf)
        self.log(f"  gripper {label}: {r}")
        self.sleep(0.5 if not self.dry else 0)
        g = self.cell.gripper_state()
        self.rec["grip"].append({"label": label, "width": g.get("width"), "grip_detected": g.get("grip_detected")})
        return g

    def grab(self, tag):
        try:
            f = self.frames.grab(tag, self.k) if isinstance(self.frames, OpCheckFrames) else self.frames.grab(tag)
        except Exception as e:  # noqa: BLE001
            self.log(f"  stills {tag}: FAILED {type(e).__name__}: {e}")
            return {"tag": tag, "error": str(e), "cam1": None, "cam2": None, "cam2_bgr": None, "tcp_pose": self.cell.state()["tcp_pose"]}
        return f

    def numeric_holder(self, frame):
        """the numeric holder check (solution/runtime seg_check nearest reference): the decider (KIT-ADR-008 am.7)"""
        if not frame.get("cam1"):
            return {"state": None, "error": "no cam1 frame"}
        import cv2
        return align.holder_numeric(cv2.imread(frame["cam1"]))

    def holder(self, tag, expect, frame):
        if not frame.get("cam1"):
            return {"state": None, "error": "no cam1 frame"}
        r = self.vlm.holder(frame["cam1"])
        self.log(f"  VLM holder at {tag}: {r.get('state')} (expect {expect}) {r.get('votes', '')}")
        return r

    def clear(self, segment):
        """KIT-ADR-012 am.1: the work area must be free before every motion segment (autorun/workspace_clear.py, fresh cam1)"""
        if self.dry or not WORKSPACE_CLEAR.is_file():
            self.log(f"  workspace check before {segment}: {'skipped (dry-run)' if self.dry else 'workspace_clear.py missing'}")
            return
        for attempt in range(1, 4):
            r = subprocess.run([sys.executable, str(WORKSPACE_CLEAR)], capture_output=True, text=True, timeout=60)
            line = (r.stdout or r.stderr).strip().splitlines()[-1:] or [""]
            self.rec["workspace"].append({"segment": segment, "attempt": attempt, "rc": r.returncode, "line": line[0][:200]})
            if r.returncode == 0:
                return
            self.log(f"  workspace check before {segment}: rc {r.returncode} {line[0][:160]} (attempt {attempt}/3)")
            self.sleep(5.0)
        raise HardFail(f"workspace not clear before {segment}: {line[0][:160]}")

    # ---------------------------------------------------------------- Jacobian (no measured J at a look pose)
    def measure_jacobian(self, total, look, pose=C.LOOK, ref_size=None):
        """four guarded +-2 mm tool x / y test moves (move_j via correct.py, guard kind offset) around taught `pose` + total; scene
        shifts of cam2 (estimate_offset after vs before, frames resized to ref_size) -> J saved as jacobians/<pose>.json"""
        import cv2
        from servo import jacobian as jac
        from servo import offset as off
        from servo.first_plug import check_fit
        size = ref_size or (self.est.goal.shape[1], self.est.goal.shape[0])
        ref = cv2.resize(look["cam2_bgr"], size, interpolation=cv2.INTER_AREA) if look.get("cam2_bgr") is not None else None
        moves, shifts = [], []
        for name, step in (("+x", (JAC_STEP_MM, 0)), ("-x", (-JAC_STEP_MM, 0)), ("+y", (0, JAC_STEP_MM)), ("-y", (0, -JAC_STEP_MM))):
            tgt = C.compose(total, {"dx_mm": step[0], "dy_mm": step[1], "dz_mm": 0.0, "dyaw_deg": 0.0})
            p = self.plan_total(tgt, kind="offset", pose=pose)
            self.move(f"jacobian {pose} {name}", p["q_target"], SPEED["jacobian"], p)
            f = self.grab(f"r{self.k}_jac_{pose}_{name.replace('+', 'p').replace('-', 'm')}")
            if not self.dry:
                if ref is None or f.get("cam2_bgr") is None:
                    raise HardFail(f"jacobian {pose} {name}: no cam2 frame")
                o = off.estimate_offset(cv2.resize(f["cam2_bgr"], size, interpolation=cv2.INTER_AREA), ref)
                if o["conf"] < 0.5:
                    raise HardFail(f"jacobian {pose} move {name}: confidence {o['conf']:.2f} < 0.5")
                moves.append(list(step))
                shifts.append([o["dx_px"], o["dy_px"]])
            back = self.plan_total(total, kind="offset", pose=pose)
            self.move(f"jacobian {pose} back from {name}", back["q_target"], SPEED["jacobian"], back)
        if self.dry:
            self.log(f"  jacobian {pose}: dry-run, nothing measured or saved")
            return None
        fit = jac.fit_jacobian(moves, shifts)
        why = check_fit(fit)
        extra = {"moves_mm": moves, "shifts_px": shifts, "step_mm": JAC_STEP_MM, "pixel_frame": list(size),
                 "how": "adaptive/rounds.py: move_j via the differential FK (correct.py), frames resized to the reference frame size"}
        if why:
            raise HardFail(f"degenerate Jacobian at {pose} rejected: {why} (not saved)")
        p = jac.save_jacobian(pose, fit, extra, root=self.cfg.get("jacobian_root"))
        self.log(f"  jacobian {pose} saved {p}: J {np.round(fit['J'], 2).tolist()} cond {fit['cond']:.1f}")
        self.rec.setdefault("jacobians", {})[pose] = {"path": str(p), **fit}
        return fit

    # ---------------------------------------------------------------- look / correct
    def look_loop(self, total, desired):
        corrections = MAX_CORRECTIONS - getattr(self, "budget", MAX_CORRECTIONS)
        no_answer = 0
        i = 0
        while True:
            f = self.grab(f"r{self.k}_1_approach1_i{len(self.rec['looks'])}")
            st = self.cell.state()
            lk = {"i": len(self.rec["looks"]), "cam1": f.get("cam1"), "cam2": f.get("cam2"), "tcp_pose": st["tcp_pose"], "joints": st["position"][:6],
                  "commanded_total": total}
            if f.get("cam2_bgr") is None:
                ans = None if self.dry else {"error": f.get("error", "no cam2 frame")}
                if self.dry:
                    lk["estimate"] = None
                    lk["residual"] = {"dx_mm": 0.0, "dy_mm": 0.0, "dz_mm": 0.0, "dyaw_deg": 0.0}
                    lk["note"] = "dry-run without a frame: no estimate, residual taken as 0"
                    self.rec["looks"].append(lk)
                    self.log(f"  look {i}: no frame (dry-run): residual 0")
                    return total, lk
            else:
                ans = self.est.estimate(f["cam2_bgr"])
            lk["estimate"] = ans
            if not ans or ans.get("error"):
                no_answer += 1
                self.rec["looks"].append(lk)
                self.log(f"  look {i}: no estimate ({(ans or {}).get('error', 'None')}), grab {no_answer}/{MAX_GRABS}")
                if no_answer >= MAX_GRABS:
                    self.op("after_approach", "retry", {"reason": f"no estimate after {MAX_GRABS} grabs"})
                    raise SoftFail(f"no estimate after {MAX_GRABS} grabs")
                i += 1
                continue
            res = {k: float(ans.get(k, 0.0)) for k in ("dx_mm", "dy_mm", "dz_mm", "dyaw_deg")}
            lk["residual"] = res
            self.rec["looks"].append(lk)
            n, y = tnorm(res), abs(res["dyaw_deg"])
            self.log(f"  look {i}: estimate {fmt(res)} conf {float(ans.get('conf', float('nan'))):.2f} |res| {n:.2f} mm "
                     f"({ans.get('info', {}).get('method', '') if isinstance(ans.get('info'), dict) else ''})")
            if n <= CONVERGE_MM and y <= CONVERGE_DEG:
                return total, lk
            if corrections >= MAX_CORRECTIONS:
                if n <= ACCEPT_MM and y <= ACCEPT_DEG:
                    self.log(f"  residual {n:.2f} mm after {corrections} corrections: within {ACCEPT_MM} mm, grasp")
                    lk["note"] = f"not converged under {CONVERGE_MM} mm, accepted under {ACCEPT_MM} mm"
                    return total, lk
                self.op("after_approach", "retry", {"reason": f"residual {n:.2f} mm / {y:.2f} deg after {corrections} corrections"})
                raise SoftFail(f"residual {n:.2f} mm after {corrections} corrections")
            new, step, hit = correct.step_toward(total, res)
            p = self.plan_total(new, kind="correction")
            self.rec["corrections"].append({"i": i, "residual": res, "step": step, "step_clamped": hit, "total_before": total,
                                            "total_after": p["used"], "total_clamped": p["clamped"]})
            self.move(f"correction {corrections + 1}", p["q_target"], SPEED["correct"], p)
            total = p["used"]
            corrections += 1
            self.budget = MAX_CORRECTIONS - corrections
            i += 1

    # ---------------------------------------------------------------- one round
    def run(self, k):
        self.k = k
        self.new_rec(k)
        self.log(f"=== ROUND {k} === {self.prior.summary()}")
        return self._guarded(k, self._run)

    def new_rec(self, k):
        self.rec = {"round_id": f"{pathlib.Path(str(self.cfg.get('set'))).name}/r{k}", "round": k, "set": str(self.cfg.get("set")),
                    "estimator": {"name": self.est.name, "ref": self.est.ref, "goal": self.est.goal_path, "calibrated": self.est.calibrated,
                                  "notes": self.est.notes},
                    "prior_before": self.prior.to_dict(), "looks": [], "corrections": [], "plans": [], "moves": [], "grip": [], "ops": [],
                    "vlm": {}, "workspace": [], "putback": {"align": [], "seat": [], "release": []}, "dry_run": self.dry}
        return self.rec

    def _guarded(self, k, body):
        try:
            body()
            self.rec["outcome"], self.rec["reason"] = "success", "all operations proceed"
        except SoftFail as e:
            self.rec["outcome"], self.rec["reason"] = "soft_fail", str(e)
            self.log(f"SOFT FAIL round {k}: {e}")
            self._recover_soft()
        except HardFail as e:
            # no STOP here: a check that aborts leaves the arm standing where it is (enabled, gripper as it is). STOP is sent only on a
            # motion anomaly, by monitored_move_j itself (envelope, mode, move_j error).
            self.rec["outcome"], self.rec["reason"] = "hard_fail", str(e)
            self.log(f"HARD FAIL round {k}: {e} (the arm stands where it is; resume: --resume putback when the plug is held)")
        return self.rec

    def _recover_soft(self):
        """soft fail: open, leave along the plug axis to pull_out (corrected when known), hover"""
        try:
            self.gripper("open (soft fail)", GRIP_OPEN)
            gp = self.rec.get("_grasp_plan")
            if gp is not None:
                pp = self.plan_transfer(C.PULL, gp)
                self.move("leave to pull_out_corrected (soft fail)", pp["q_target"], SPEED["leave"], pp)
            self.move("hover (soft fail)", self.T[C.HOVER]["joints"], SPEED["hover"])
        except HardFail as e:
            self.rec["outcome"], self.rec["reason"] = "hard_fail", f"recovery after a soft fail: {e}"
            self.log(f"HARD FAIL during the soft-fail recovery: {e}")

    def _run(self):
        k = self.k
        self.clear("hover")
        self.move("hover pre_connector1", self.T[C.HOVER]["joints"], SPEED["hover"])
        fr = {"f": self.grab(f"r{k}_0_hover")}
        if self.oc_on:
            def regrab0():
                fr["f"] = self.grab(f"r{k}_0_hover_b")
            d = self.checked("before_round", "proceed", {}, lambda att: self.oc.check("before_round", k, att, cam1=fr["f"].get("cam1")),
                             regrab0)
        else:
            num = self.numeric_holder(fr["f"])
            h = self.holder("hover", "FULL", fr["f"])
            self.rec["vlm"]["hover"] = h
            d = self.checked("before_round", "abort" if num.get("state") == "EMPTY" else "proceed",
                             {"holder_numeric": num, "vlm_holder_second_opinion": h.get("state")})
        if d != "proceed":
            raise HardFail(f"before_round: {d} (the plug is not standing in the holder: put it back)")
        self.gripper("open", GRIP_OPEN)

        desired = self.prior.start_correction()
        p0 = self.plan_total(desired, from_here=False)
        self.rec["prior_start"] = p0["used"]
        self.clear("approach")
        self.move("approach1 + prior", p0["q_target"], SPEED["approach"], p0)
        total = p0["used"]

        if self.est.name == "goal_image" and not self.est.calibrated and self.cfg.get("measure_jacobian", True):
            look0 = self.grab(f"r{k}_1_approach1_jacref")
            self.log("  no measured cam2 Jacobian at approach1: four guarded +-2 mm test moves (move_j via the FK)")
            p = self.measure_jacobian(total, look0, pose=C.LOOK)
            if p is not None and self.cfg.get("reload_estimator"):
                self.est = self.cfg["reload_estimator"]()
                self.rec["estimator"]["calibrated"] = self.est.calibrated

        self.budget = MAX_CORRECTIONS
        total, last = self.look_loop(total, desired)
        st = {"total": total, "last": last}
        if self.oc_on:
            def relook():
                st["total"], st["last"] = self.look_loop(st["total"], desired)
            d = self.checked("after_approach", "proceed", {"residual": last.get("residual"), "total": total},
                             lambda att: self.oc.check("after_approach", k, att, cam2=st["last"].get("cam2"), goal=self.est.goal_path)
                             if st["last"].get("cam2") else None, relook)
        else:
            k1 = self.vlm.approach(last["cam2"], self.est.goal_path) if last.get("cam2") else {"decision": None, "error": "no frame"}
            self.rec["vlm"]["approach_k1"] = k1
            builtin = "abort" if k1.get("decision") == "abort" and float(k1.get("confidence") or 0) >= 0.8 else "proceed"
            d = self.checked("after_approach", builtin, {"residual": last.get("residual"), "total": total, "vlm_k1": k1.get("decision")})
        total, last = st["total"], st["last"]
        if d != "proceed":
            raise SoftFail(f"after_approach: {d}")
        grasp_plan = self.plan_total(total, from_here=False)
        self.rec["_grasp_plan"] = grasp_plan

        g = self.gripper("close", GRIP_CLOSE)
        d = self.checked("after_grasp", "proceed" if grip_ok(g) else "retry",
                         {"width_mm": round((g.get("width") or 0) * 1000, 1), "grip_detected": g.get("grip_detected")})
        if d != "proceed":
            raise SoftFail(f"after_grasp: width {g.get('width')}, detected {g.get('grip_detected')}")

        pull = self.plan_transfer(C.PULL, grasp_plan)
        lift = self.plan_transfer(C.LIFT, grasp_plan)
        self.rec["pull_total"], self.rec["lift_total"] = pull["used"], lift["used"]
        self.clear("pull-out")
        self.move("pull_out_corrected", pull["q_target"], SPEED["pull"], pull)
        self.move("lift_up_corrected", lift["q_target"], SPEED["lift"], lift)
        g = self.cell.gripper_state()
        self.rec["grip"].append({"label": "after pull", "width": g.get("width"), "grip_detected": g.get("grip_detected")})
        fr["f2"] = self.grab(f"r{k}_2_lift_up")
        ev = {"width_mm": round((g.get("width") or 0) * 1000, 1), "grip_detected": g.get("grip_detected")}
        if self.oc_on:
            def regrab2():
                fr["f2"] = self.grab(f"r{k}_2_lift_up_b")
            d = self.checked("after_grasp_pull", "proceed" if grip_ok(g) else "abort", ev,
                             lambda att: self.oc.check("after_grasp_pull", k, att, cam1=fr["f2"].get("cam1"), gripper=g), regrab2)
        else:
            h = self.holder("lift_up", "EMPTY", fr["f2"])
            self.rec["vlm"]["after_pull"] = h
            d = self.checked("after_grasp_pull", "abort" if (not grip_ok(g) or h.get("state") == "FULL") else "proceed",
                             {**ev, "vlm_holder": h.get("state")})
        if d != "proceed":
            raise HardFail(f"after_grasp_pull: {d}: holding {grip_ok(g)}")

        self.putback_and_finish(grasp_plan, pull)

    def putback_and_finish(self, grasp_plan, pull):
        """the put-back stage (am.9), hover, after_put_back, and the round's totals"""
        k, fr = self.k, {}
        self.clear("put-back")
        self.put_back(grasp_plan, pull)
        self.clear("return to hover")
        self.move("hover pre_connector1", self.T[C.HOVER]["joints"], SPEED["hover"])
        fr["f3"] = self.grab(f"r{k}_3_put_back")  # at the hover: the arm is out of cam1's view of the holder
        if self.oc_on:
            def regrab3():
                fr["f3"] = self.grab(f"r{k}_3_put_back_b")
            d = self.checked("after_put_back", "proceed", {},
                             lambda att: self.oc.check("after_put_back", k, att, cam1=fr["f3"].get("cam1")), regrab3)
        else:
            num = self.numeric_holder(fr["f3"])
            h = self.holder("put back", "FULL", fr["f3"])
            self.rec["vlm"]["after_putback"] = h
            d = self.checked("after_put_back", "abort" if num.get("state") == "EMPTY" else "proceed",
                             {"holder_numeric": num, "vlm_holder_second_opinion": h.get("state"),
                              "note": "the numeric holder check decides (am.7); Cosmos is a second opinion"})
        if d != "proceed":
            raise HardFail(f"after_put_back: {d} (the plug may not be back upright)")

        succ = grasp_plan["target_tcp"]
        self.rec["grasp_tcp"] = succ
        self.rec["total"] = C.correction_between(self.T[C.LOOK]["tcp_pose"], succ)
        self.rec["c1_samples"] = learnlog.look_labels(self.rec["looks"], succ)

    # ---------------------------------------------------------------- resume: put the held plug back (after a hard fail at lift_up)
    def resume_putback(self, k, total, source):
        """recover + enable when not ready, refuse unless the plug is held, then the put-back stage of a full round at the given grasp
        total (tool delta from the taught approach1), hover, after_put_back, learnlog line (written by the caller)"""
        self.k = k
        self.new_rec(k)
        self.rec["resumed"] = {"stage": "putback", "total_from": source, "total": total}
        self.log(f"=== RESUME PUT-BACK (round {k}) === grasp total {fmt(total)} from {source}")

        def body():
            s = self.cell.state()
            if s.get("mode") != "ready":
                self.log(f"  mode {s.get('mode')}: recover() {self.cell.recover()}")
                self.sleep(1.0)
                self.log(f"  enable(True) {self.cell.enable(True)}")
                self.sleep(1.0)
                s = self.cell.state()
                if s.get("mode") != "ready":
                    raise HardFail(f"still not ready after recover() + enable(True): mode {s.get('mode')}")
            g = None
            for _ in range(5):
                try:
                    g = self.cell.gripper_state()
                    break
                except Exception as e:  # noqa: BLE001
                    self.log(f"  gripper_state retry: {e}")
                    self.sleep(1.0)
            self.rec["grip"].append({"label": "resume", "width": (g or {}).get("width"), "grip_detected": (g or {}).get("grip_detected")})
            if not grip_ok(g):
                self.op("resume_holding", "abort", {"gripper": g})
                raise HardFail(f"REFUSED: the plug is not held (width {(g or {}).get('width')}, detected {(g or {}).get('grip_detected')})")
            self.op("resume_holding", "proceed", {"width_mm": round(g["width"] * 1000, 1), "grip_detected": g.get("grip_detected")})
            grasp_plan = self.plan_total(total, from_here=False)
            if not grasp_plan["ok"]:
                raise HardFail("resume: grasp plan not OK: " + "; ".join(grasp_plan["reasons"]))
            self.rec["_grasp_plan"] = grasp_plan
            pull = self.plan_transfer(C.PULL, grasp_plan)
            self.rec["pull_total"] = pull["used"]
            self.putback_and_finish(grasp_plan, pull)
        return self._guarded(k, body)


    # ---------------------------------------------------------------- put-back, vision-aligned (KIT-ADR-008 am.9)
    def put_back(self, grasp_plan, pull):
        k, al, pb = self.k, self.aligner, self.rec["putback"]
        P = self.T[C.PULL]
        self.move("put back: stop above the holder (pull_out_corrected)", pull["q_target"], SPEED["putback"], pull)
        total = dict(pull["used"])
        why = al.why_unavailable() if al is not None else "no aligner"
        if al is not None and al.available and not al.calibrated and not self.dry and self.cfg.get("measure_jacobian", True):
            look = self.grab(f"r{k}_pb_jacref")
            self.log("  no measured cam2 Jacobian at pull_out: four guarded +-2 mm test moves with the plug held, above the holder")
            fit = self.measure_jacobian(total, look, pose=C.PULL, ref_size=align.GOAL_SIZE)
            al.set_jacobian(fit)
            why = al.why_unavailable()
        if why is None:
            for i in range(MAX_ALIGN_STEPS + 1):
                f = self.grab(f"r{k}_pb_align_i{i}")
                import cv2
                m = al.measure(f.get("cam2_bgr"), cv2.imread(f["cam1"]) if f.get("cam1") else None)
                m.update({"i": i, "cam2": f.get("cam2"), "cam1": f.get("cam1"), "total": total})
                pb["align"].append({kk: v for kk, v in m.items() if kk != "cam2_bgr"})
                if not m.get("ok"):
                    self.op("putback_align", "abort", {"i": i, "error": m.get("error"), "measure": m})
                    raise HardFail(f"put-back alignment: {m.get('error')} (the plug is still in the gripper above the holder)")
                self.log(f"  align {i}: plug vs opening {m['err_mm']:.2f} mm {m['err_deg']:.2f} deg (scene {m['d_scene_px']} px, plug "
                         f"{m['d_plug_px']} px, ncc {m['plug_ncc']})")
                if m["aligned"]:
                    self.op("putback_align", "proceed", {"i": i, "err_mm": m["err_mm"], "err_deg": m["err_deg"], "cam1": m.get("cam1")})
                    break
                if i == MAX_ALIGN_STEPS:
                    self.op("putback_align", "abort", {"i": i, "err_mm": m["err_mm"], "err_deg": m["err_deg"]})
                    raise HardFail(f"put-back alignment not under {align.ALIGN_MM} mm / {align.ALIGN_DEG} deg after {i} steps")
                new, step, hit = correct.step_toward(total, m["move"])
                p = self.plan_total(new, kind="correction", pose=C.PULL)
                self.move(f"put back: align step {i + 1}", p["q_target"], SPEED["correct"], p)
                total = p["used"]
        else:
            self.op("putback_align", "proceed", {"ALIGNMENT UNAVAILABLE": why,
                                                 "fallback": "seat at the pose the plug came out of (grasp corrected), seat + release checks"})
        above = self.plan_total(total, kind="correction", from_here=False, pose=C.PULL)
        L = correct.base_displacement(P["tcp_pose"], above["target_tcp"])
        seat = correct.transfer_plan(self.T["grasp1"]["joints"], self.T["grasp1"]["tcp_pose"], L, above["used"]["dyaw_deg"], fk=self.fk)
        pb["above_total"], pb["seat_target_tcp"] = total, seat["target_tcp"]

        for attempt in range(1, MAX_SEAT_TRIES + 1):
            r = self.move(f"put back: push along the axis to the seat (try {attempt})", seat["q_target"], SPEED["seat"], seat)
            fs = self.grab(f"r{k}_pb_seat_t{attempt}")
            sc = align.seat_check(r.get("tcp_after") or self.cell.state()["tcp_pose"], seat["target_tcp"], fs.get("cam2_bgr"),
                                  al.held if al is not None else None)
            pb["seat"].append({"attempt": attempt, **sc, "cam2": fs.get("cam2")})
            if sc["ok"]:
                self.op("putback_seat", "proceed", {"attempt": attempt, **sc})
                break
            self.op("putback_seat", "retry" if attempt < MAX_SEAT_TRIES else "abort", {"attempt": attempt, **sc})
            if attempt == MAX_SEAT_TRIES:
                raise HardFail(f"put-back seat check failed {attempt} times (gripper still closed on the plug): {sc}")
            self.move("put back: lift back above the holder (still holding)", above["q_target"], SPEED["seat"], above)

        for regrasp in range(MAX_REGRASPS + 1):
            self.gripper("open after the seat check", GRIP_OPEN)
            self.sleep(1.0 if not self.dry else 0)
            self.move("slow leave to above the holder", above["q_target"], SPEED["leave"] if regrasp == 0 else 0.03, above)
            fr = self.grab(f"r{k}_pb_release_{regrasp}")
            import cv2
            hanging = None
            if fr.get("cam2_bgr") is not None:
                st = align.seated_strip(fr["cam2_bgr"])
                hanging = {**st, "hanging": st.get("seated") is False}
            num = align.holder_numeric(cv2.imread(fr["cam1"])) if fr.get("cam1") else {"state": None}
            pb["release"].append({"regrasp": regrasp, "cam2_plug": hanging, "holder_numeric": num, "cam1": fr.get("cam1"),
                                  "cam2": fr.get("cam2")})
            if not (hanging and hanging["hanging"]):
                self.op("putback_release", "proceed", {"regrasp": regrasp, "cam2_plug": hanging, "holder_numeric_cam1": num.get("state"),
                                                       "note": "the hover column test (op_check after_put_back) decides"})
                return
            if regrasp == MAX_REGRASPS:
                self.op("putback_release", "abort", {"regrasp": regrasp, "cam2_plug": hanging})
                raise HardFail(f"the plug came out with the gripper {regrasp + 1} times")
            self.op("putback_release", "retry", {"regrasp": regrasp, "cam2_plug": hanging, "action": "re-grasp and push again"})
            self.move("re-grasp: down to the seat (open)", seat["q_target"], SPEED["seat"], seat)
            g = self.gripper("re-grasp close", GRIP_CLOSE)
            if not grip_ok(g):
                raise HardFail(f"re-grasp: not holding (width {g.get('width')}), the plug state is unknown")
            r = self.move("re-grasp: push to the seat again", seat["q_target"], SPEED["seat"], seat)
            sc = align.seat_check(r.get("tcp_after") or self.cell.state()["tcp_pose"], seat["target_tcp"])
            pb["seat"].append({"attempt": f"regrasp {regrasp + 1}", **sc})
            if not sc["ok"]:
                raise HardFail(f"re-grasp seat check failed: {sc}")

# ---------------------------------------------------------------- the cycle
def finish_round(rec, prior, paths, dry, log=print):
    """learnlog line + prior update or failure record; returns the line written (dry: what would be written)"""
    rec = {k: v for k, v in rec.items() if not k.startswith("_")}
    if rec["outcome"] == "success":
        prior.update_success(rec["total"], {"round_id": rec["round_id"]})
    if dry:
        log(f"  dry-run: would append to rounds.jsonl ({len(rec.get('c1_samples', []))} C1 samples) and "
            + ("update the prior -> " + prior.summary() if rec["outcome"] == "success" else "append to failures.jsonl"))
        return rec
    line = learnlog.append_round(paths["rounds"], rec)
    if rec["outcome"] == "success":
        prior.save(paths["prior"])
        log(f"  prior updated: {prior.summary()}")
    else:
        record_failure(paths["failures"], {"round_id": rec["round_id"], "outcome": rec["outcome"], "reason": rec["reason"],
                                           "looks": rec.get("looks"), "ops": rec.get("ops")})
    return line


def write_round_report(set_dir, rec):
    p = pathlib.Path(set_dir) / "report.md"
    lines = [f"## Round {rec['round']}: {rec['outcome'].upper()} ({rec['reason']})", "",
             f"- estimator {rec['estimator']['name']} (ref {rec['estimator']['ref']}, Jacobian {'measured' if rec['estimator']['calibrated'] else 'NOMINAL'})",
             f"- prior before: n {rec['prior_before']['n_success']}, start {fmt(rec.get('prior_start', {}))}"]
    for lk in rec.get("looks", []):
        lines.append(f"- look {lk['i']}: residual {fmt(lk['residual']) if lk.get('residual') else 'none'} at commanded total "
                     f"{fmt(lk['commanded_total'])}")
    for c in rec.get("corrections", []):
        lines.append(f"- correction: step {fmt(c['step'])}{' (clamped)' if c['step_clamped'] else ''} -> total {fmt(c['total_after'])}")
    for o in rec.get("ops", []):
        lines.append(f"- op {o['op']}: {o['decision']} ({o['source']})")
    if rec.get("total"):
        lines.append(f"- applied total correction: {fmt(rec['total'])}; C1 samples {len(rec.get('c1_samples', []))}")
    lines.append(f"- moves: {len(rec.get('moves', []))}, max joint error "
                 f"{max([m.get('joint_err_deg') or 0 for m in rec.get('moves', [])] or [0]):.3f} deg")
    with open(p, "a") as fh:
        fh.write("\n".join(lines) + "\n\n")
    return p


def maybe_retrain(paths, every, log=print):
    rounds = learnlog.read_rounds(paths["rounds"])
    n = sum(1 for r in rounds if r.get("outcome") == "success")
    if every and n and n % every == 0:
        lg = open(paths["root"] / "retrain.log", "a")
        p = subprocess.Popen(["bash", str(HERE / "retrain.sh")], stdout=lg, stderr=subprocess.STDOUT, start_new_session=True,
                             cwd=str(C.TASK))
        log(f"  retrain.sh started in the background (pid {p.pid}, {n} successful rounds), log {paths['root'] / 'retrain.log'}")
        return p
    return None


def parse(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("rounds", type=int, nargs="?", default=1)
    ap.add_argument("--resume", choices=("putback",), default=None,
                    help="putback: the plug is held (e.g. after a hard fail at lift_up): recover/enable, put it back as in a round, hover, log")
    ap.add_argument("--putback-only", action="store_true", help="same as --resume putback")
    ap.add_argument("--total", default=None, help="resume: grasp total 'dx,dy,dz,dyaw' (mm, deg) from the taught approach1 "
                                                   "(default: the last line of rounds.jsonl, else the prior start)")
    ap.add_argument("--estimator", default="goal_image", help="goal_image (default) | c1 | c2")
    ap.add_argument("--estimator-ref", choices=("taught", "success"), default=None)
    ap.add_argument("--goal", default=None, help="goal cam2 frame (default: the program's taught approach1 frame)")
    ap.add_argument("--program", default=C.PROGRAM)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--frames", nargs="*", default=None, help="dry-run: cam2 files for the looks (in order; the last repeats)")
    ap.add_argument("--cam1", default=None, help="dry-run: a cam1 file for the holder questions")
    ap.add_argument("--no-vlm", action="store_true", help="no Cosmos calls (op_check gets --no-cosmos)")
    ap.add_argument("--no-op-check", action="store_true", help="dry-run: do not call op_check.py on the frame files")
    ap.add_argument("--no-jacobian-measure", action="store_true", help="do not measure the cam2 Jacobian when it is missing")
    ap.add_argument("--retrain-every", type=int, default=10)
    ap.add_argument("--state-dir", default=None, help="folder of prior.json / rounds.jsonl (default local-only/vision/adaptive)")
    ap.add_argument("--set", default=None, help="run folder (default runs/<date>-adaptive-<HHMM>)")
    return ap.parse_args(argv)


def resume_total(a, rounds_path, prior):
    """(total, source) for --resume putback"""
    if a.total:
        v = [float(x) for x in a.total.split(",")]
        return C.delta_dict((v + [0, 0, 0, 0])[:4]), "--total"
    rs = learnlog.read_rounds(rounds_path)
    if rs:
        r = rs[-1]
        if r.get("total"):
            return {kk: r["total"][kk] for kk in ("dx_mm", "dy_mm", "dz_mm", "dyaw_deg")}, f"rounds.jsonl {r.get('round_id')} total"
        if r.get("corrections"):
            return dict(r["corrections"][-1]["total_after"]), f"rounds.jsonl {r.get('round_id')} last correction"
        if r.get("prior_start"):
            return dict(r["prior_start"]), f"rounds.jsonl {r.get('round_id')} prior start"
    return prior.start_correction(), "prior start (no rounds.jsonl line)"


def main(argv=None):
    a = parse(argv)
    if a.putback_only:
        a.resume = "putback"
    dry = a.dry_run
    root = pathlib.Path(tempfile.mkdtemp(prefix="adaptive-dry-")) if dry and not a.state_dir else C.adaptive_dir(a.state_dir)
    paths = {"root": root, "prior": root / "prior.json", "rounds": root / "rounds.jsonl", "failures": root / "failures.jsonl"}
    set_dir = pathlib.Path(a.set) if a.set else ((root / "set") if dry else RUNS / f"{datetime.date.today()}-adaptive-{time.strftime('%H%M')}")
    set_dir.mkdir(parents=True, exist_ok=True)
    import estimators
    try:
        mk = lambda: estimators.load(a.estimator, ref=a.estimator_ref, goal=a.goal, program=a.program)  # noqa: E731
        est = mk()
    except estimators.EstimatorUnavailable as e:
        print(f"REFUSED before any motion: {e}")
        return 3
    prior = Prior.load(C.adaptive_dir(a.state_dir) / "prior.json") if dry else Prior.load(paths["prior"])
    taught = C.taught_poses(a.program)
    fk = correct.default_fk()
    if dry:
        cell = FakeCell(taught, fk, start=C.HOVER)
        frames = FileFrames(set_dir, cell, cam2=a.frames, cam1=a.cam1)
        vlm = NoVLM() if a.no_vlm or not a.cam1 else CosmosVLM(log_path=set_dir / "supervisor.jsonl")
        oc = OpCheck(set_dir, no_cosmos=a.no_vlm) if (a.frames and not a.no_op_check) else None  # file checks only, no grab
        sleep = lambda s: None  # noqa: E731
    else:
        from cells import connect_real
        cell = connect_real()
        oc = OpCheck(set_dir, no_cosmos=a.no_vlm)
        frames = OpCheckFrames(oc, cell) if oc.available else StreamFrames(set_dir, cell)
        vlm = NoVLM() if a.no_vlm else CosmosVLM(log_path=set_dir / "supervisor.jsonl")
        sleep = time.sleep
    print(f"adaptive: {a.rounds} round(s), estimator {est.name} (ref {est.ref}, Jacobian {'measured' if est.calibrated else 'NOMINAL: will be measured'}),"
          f" goal {est.goal_path}, {'DRY-RUN (no robot)' if dry else 'LIVE'}, set {set_dir}, state {root}")
    for n in est.notes:
        print("  note:", n)
    cfg = {"program": a.program, "dry_run": dry, "set": set_dir, "ops_path": set_dir / "adaptive_ops.jsonl", "measure_jacobian": not a.no_jacobian_measure,
           "reload_estimator": mk, "jacobian_root": (root / "jacobians") if dry else None,
           "aligner": align.PutBackAligner(a.state_dir)}
    print(f"  op_check: {'yes (' + str(oc.script) + ')' if oc is not None and oc.available else 'no: built-in checks'}; frames "
          f"{type(frames).__name__}")
    rnd = Round(cell, frames, est, vlm, oc, prior, cfg, fk=fk, taught=taught, sleep=sleep)
    if a.resume == "putback":
        total, src = resume_total(a, C.adaptive_dir(a.state_dir) / "rounds.jsonl", prior)
        if dry:  # the fake arm stands where the live one does: at lift_up_corrected, disabled, holding the plug
            g = correct.joint_delta_for_tool_delta(taught[C.LOOK]["joints"], total["dx_mm"], total["dy_mm"], total["dz_mm"], total["dyaw_deg"],
                                                   tcp_taught=taught[C.LOOK]["tcp_pose"], fk=fk)
            L = correct.base_displacement(taught[C.LOOK]["tcp_pose"], g["target_tcp"])
            cell.q = np.array(correct.transfer_plan(taught[C.LIFT]["joints"], taught[C.LIFT]["tcp_pose"], L, total["dyaw_deg"], fk=fk)["q_target"])
            cell.width, cell.detect, cell.mode = 0.0122, True, "disabled"
        rec = rnd.resume_putback(1, total, src)
        finish_round(rec, prior, paths, dry)
        write_round_report(set_dir, rec)
        print(f"RESUME PUT-BACK {rec['outcome'].upper()}: {rec['reason']} -> {set_dir}")
        return 0 if rec["outcome"] == "success" else 1
    ok, soft_row = 0, 0
    for k in range(1, a.rounds + 1):
        rec = rnd.run(k)
        finish_round(rec, prior, paths, dry)
        write_round_report(set_dir, rec)
        if rec["outcome"] == "success":
            ok, soft_row = ok + 1, 0
            print(f"ROUND {k} OK: total {fmt(rec['total'])}")
            if not dry:
                maybe_retrain(paths, a.retrain_every)
        elif rec["outcome"] == "soft_fail":
            soft_row += 1
            if soft_row >= 2:
                print("STOP: two soft fails in a row")
                break
        else:
            print(f"STOP: hard fail: {rec['reason']}")
            break
    print(f"ADAPTIVE DONE ok={ok}/{a.rounds} -> {set_dir} ({prior.summary()})")
    return 0 if ok == a.rounds else 1


if __name__ == "__main__":
    sys.exit(main())
