# Brainstorm: switchgear kitting (C03) vs cable insertion

Status: **open, collecting ideas** (branch `brainstorm`). Started 2026-12-12.
The question: which of the two tasks do we build, and with which approach? Add ideas freely; we sort them at the end.
A choice that changes the task becomes a KIT-ADR (KIT-ADR-002 currently says C03; KIT-ADR-003 is PROPOSED).

## What we already have

| | Switchgear kitting (C03) | Cable insertion |
| --- | --- | --- |
| Brief | [kitting_description.md](../../_tasks/2026-12-12-c03-kitting/task-design/inputs/kitting_description.md) | not in the repo yet: add it here |
| Deck | [C03-inspect-before-you-kit.pptx](../../docs/deck/C03-inspect-before-you-kit.pptx) | [cable-insertion-reach-and-click.pptx](../../docs/deck/cable-insertion-reach-and-click.pptx): "learn the reach, engineer the click" |
| Plan / decisions | [plan review](../../_tasks/2026-12-12-c03-kitting/review/2026-12-12-plan-review.md), [KIT-ADR-002](../../_tasks/2026-12-12-c03-kitting/architecture/adr/KIT-ADR-002-challenge-c03-and-cell-choice.md), [KIT-ADR-003](../../_tasks/2026-12-12-c03-kitting/architecture/adr/KIT-ADR-003-c03-runs-two-tracks-scripted-kitting-for-the-demo-and-a-gr00t-policy-for-the-nvidia.md) (PROPOSED) | the deck only |
| Research | [_analysis/2026-12-12-c03-research/](../2026-12-12-c03-research/), [reject-threshold explainer](../../docs/explainers/reject-threshold.html) | |

## What our cell gives either task

Measured on UFactory_850_3 on 2026-12-12 ([configs/cell.yaml](../../configs/cell.yaml), `by-pc/*/logs/`):
- UFactory 850, 6 joints; `move_j/l/c`, `servo`, `servo_pose`, `freedrive`, `jog`, recording
- WSG 50-110 gripper: 0–110 mm, 5–80 N force limit; its reported force is not the grip force
- **No wrench**: no force/torque reading at the tool (joint currents only)
- **One camera**: `cam1`, a top view, 1920×1200, no depth, no wrist camera
- ~30 ms per call from a laptop; no workspace box configured on the cell

## Ideas

One block per idea; copy the template. Any task, any size.

```
### <short name>  (task: kitting | cable | both)   - <who>
What: one or two lines.
Why it might win: which judging area it scores (Demonstration, Run quality, Pipeline, UI, Creativity).
Needs: hardware, data, time.
Risk: what kills it, given the cell above.
```

## Comparing the two tasks

Fill in once there are ideas on both sides.

| | Kitting (C03) | Cable insertion |
| --- | --- | --- |
| Fits our cell (one top camera, no F/T) | | |
| A working demo by Sat 18:00 | | |
| Learned policy / NVIDIA pipeline story | | |
| What the judges can vary live | | |
| Biggest risk | | |

## Open questions

- Is cable insertion still open to us, or is the cell / challenge assignment fixed (KIT-ADR-002)?
- Cable insertion without force/torque: is a current-based or vision-only "click" check good enough?

## Shortlist

(at the end)
