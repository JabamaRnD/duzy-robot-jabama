## Round 1: HARD_FAIL (put back: back to the best align pose (look 1): move_j failed: stopped: arm stopped; mode disabled)

- estimator goal_image (ref taught, Jacobian measured)
- prior before: n 1, start (-0.35, +0.07, +0.00) mm yaw -0.00 deg
- look 0: residual (-1.05, +0.36, +0.00) mm yaw -0.34 deg at commanded total (-0.35, +0.07, +0.00) mm yaw -0.00 deg
- look 1: residual (+0.04, -0.06, +0.00) mm yaw -0.20 deg at commanded total (-1.40, +0.43, +0.00) mm yaw -0.00 deg
- correction: step (-1.05, +0.36, +0.00) mm yaw +0.00 deg -> total (-1.40, +0.43, +0.00) mm yaw -0.00 deg
- op before_round: proceed (builtin+op_check)
- op after_approach: proceed (builtin+op_check)
- op after_grasp: proceed (builtin)
- op still_S1: logged (builtin)
- op still_S2: logged (builtin)
- op still_S2: logged (builtin)
- op after_grasp_pull: proceed (builtin+op_check)
- still S1 approach1_closed: ok (1 grab(s)); width 12.16 mm, current [-0.153, 2.727, -1.457, -0.083, -0.05, 0.05]
- still S2 pull_out: ok (1 grab(s)); width 12.08 mm, current [0.02, 2.82, -1.14, -0.03, -0.047, 0.06]
- still S2 lift_up: ok (1 grab(s)); width 12.07 mm, current [0.07, 2.562, -1.538, -0.108, -0.06, -0.068]
- held plug S2_pull_out vs S1: (-0.83, +0.34) px = (+0.81, -0.21) mm
- held plug S2_lift_up vs S1: (-0.88, -0.17) px = (+0.85, +0.08) mm
- plug offset in the gripper NOT measured by the alignment (no held-plug reference cam2_pull_out_aligned.jpg): it registers the scene only; the S1 -> S3 held-plug shift below is the measurement of the plug in the fingers
- moves: 9, max joint error 0.404 deg

