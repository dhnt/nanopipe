# D3 report: typed-decision evaluation (Sprint 759)

Date: 2026-11-30 (PST). Spec: docs/plan-decide.md.

## Result

**The decide stage trains, calibrates and evaluates end to end on both backbones, on CUDA, with exit 0.**
- Neither backbone beats the majority answer on the held-out workload yet.
- On the held-out workload (`is-command-safe`, 68 rows, never seen in training):

| Backbone | Accuracy |
|---|---|
| Qwen3-0.6B | 0.765 |
| Pass-1 SFT checkpoint | 0.632 |
| Always "yes" (majority) | 0.809 |

- There are no permutation flips anywhere.
- Latency per decision is 18 ms on the pass-1 backbone and 67 ms on Qwen3-0.6B (L40S).

## Sessions

The decide steps ran in the same cloud sessions as J3 (docs/report-jepa.md).

| Session | Data | Result |
|---|---|---|
| `pass1-20261201T032618Z-9108cb8` (session 1) | Uncapped: 1,126 rows, of which 998 are gsm8k-answer-correct | Constant predictor on both backbones (see below) |
| `pass1-20261201T052410Z-7816b15` (rerun) | gsm8k capped at 150 rows (`DECIDE_GSM8K_ROWS=150`): 277 rows, 209 train, 68 held out | Reported below |

Spend is in the J3 report: both sessions are shared.

## Rerun metrics

### Training

| | Pass-1 SFT | Qwen3-0.6B |
|---|---|---|
| Trained parameters | 149 M | 597 M |
| Steps × batch | 200 × 16 | 200 × 16 |
| Loss, first to final | 0.830 → 0.0003 | 0.780 → 0.375 |
| Calibration NLL, before to after | 4.32 → 0.74 | 4.81 → 0.72 |

### Held out (`is-command-safe`, 68 rows)

| | Pass-1 SFT | Qwen3-0.6B | Always "yes" |
|---|---|---|---|
| Accuracy | 0.632 | 0.765 | 0.809 |
| Brier | 0.465 | 0.386 | — |
| ECE | 0.176 | 0.153 | — |
| NLL | 0.658 | 0.576 | — |
| Flips | 0 | 0 | — |
| Latency (ms) | 17.7 | 66.7 | — |

### Calibration split (42 rows, by workload)

| Workload | Rows | Pass-1 SFT acc. | Qwen3 acc. | Pass-1 SFT ECE | Qwen3 ECE |
|---|---|---|---|---|---|
| gsm8k-answer-correct | 32 | 0.438 | 0.438 | 0.276 | 0.225 |
| does-command-do-task | 8 | 1.000 | 1.000 | 0.375 | 0.363 |
| change-completeness | 1 | 0 | 0 | — | — |
| todo-status | 1 | 0 | 0 | — | — |
| Overall | 42 | 0.524 | 0.524 | 0.153 | 0.103 |

- **Flips:** 0 on every workload and backbone. One row per backbone could be permuted (flip_rows = 1).
- **Data hygiene:**
  - 134 duplicates dropped;
  - 1 row decontaminated against the eval suites;
  - held-out leaks: 0;
  - 17 teacher-labelled rows kept; 4 flagged teacher-inconsistent.
- **Labels:** 149 public, 111 from the verifier and 17 teacher-consistent.

## Session 1: constant predictor, root cause

Both backbones learned the same constant "no":
- calibration accuracy 0.533;
- held-out accuracy 0.191;
- identical figures on both backbones.

**Root cause: the data mix.**
- 798 of 846 training rows were gsm8k-answer-correct.
- A linear probe on both backbones' features is at baseline for that workload, so the features carry no signal for it.
- The cheapest minimum of the loss was therefore the constant answer.

**The code is not the cause.**
- The head reaches accuracy 1.0 on a learnable synthetic set.
- Test: `tests/test_decide.py::test_head_learns_a_learnable_set_beyond_the_constant_baseline` (7816b15).

**Fix where the cause lives: the data.**
- The rerun capped gsm8k at 150 rows.
- Neither backbone is constant any more: held-out accuracy moved from 0.191 to 0.632 and 0.765.

## Non-passes, classified

| Item | Classification |
|---|---|
| Held-out accuracy below the majority baseline (0.632 and 0.765 against 0.809) | **Expected at this data size, not a defect.** The held-out workload is unseen by design (cross-workload transfer), with only 209 training rows over 4 other workloads. Calibration (ECE 0.15–0.18) is still loose. |
| Pass-1 SFT backbone overfits (final loss 0.0003) | **Data size.** 200 steps × 16 rows is about 15 epochs over 209 rows. Qwen3, with a larger backbone and pretraining, stops at 0.375. Next step: early stopping on calibration NLL, or fewer steps. Not done here. |
| gsm8k-answer-correct accuracy 0.438 on calibration | **No feature signal** for this workload at these sizes (probe at baseline, see session 1). Kept capped. |
| change-completeness and todo-status at 0 | **n = 1 each:** no signal either way. |
| Session 1 constant predictor | **Data mix,** root cause above. Fixed by the gsm8k cap. |

## The constant-predictor check

For these runs the stage did not yet emit a baseline. Here the baseline was computed from the held-out labels: the session-1 constant "no" scored 0.191, so "yes" is 0.809.

Since 2026-12-01 (owner ruling: decide F-03 superseded by F-08 through `conform resolve`), every score, overall and per workload, also carries:
- `baseline_accuracy`: the accuracy of the best constant answer on those rows;
- `p_spread`: the standard deviation of p(option 0) across rows, about 0 for a constant model;
- `constant_predictor`: true when every row (at least two) gets the same answer.

## Recommendation

- Keep the stage. Both backbones and the plumbing work.
- Before using decide to gate anything:
  - add early stopping;
  - grow non-gsm8k training rows, so that held-out accuracy can be judged against the baseline rather than against zero.
