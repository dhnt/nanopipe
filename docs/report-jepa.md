# J3 report: SFT default vs LLM-JEPA (Sprint 758)

Date: 2026-11-30 (PST). Spec: docs/plan-jepa.md.

## Result

**At pass-1 size, LLM-JEPA shows no CORE gain over default SFT that the noise could not explain.**
- Lambda 2 and 4 both average 0.015 above default (0.273 against 0.258).
- Lambda 1 averages 0.023 below default.
- One run's standard error is about 0.031 (CORE, n = 200), and a difference of two 3-seed means has one of about 0.025.
- Lambda 1 is lower on all three seeds, so it is the one direction worth a larger follow-up.

The swap itself works: every arm and seed trained and evaluated with exit 0 on CUDA. The JEPA term trains as designed: it falls from 0.160 to 0.011–0.028, depending on lambda.

## Setup

- **Start checkpoint:** the longctx output of P1 run `pass1-20261130T231635Z-9938c58`, restored with `PASS1_RESTORE_FROM`.
- **Job:** `tools/cloud/jobs/ab-758-759.bsh` (J3 and D3 in one session).
- **Arms:**
  - `SFT_IMPL=default`
  - `SFT_IMPL=jepa` with k = 0 and lambda 1, 2 and 4.
- **Seeds:** 42 (the profile seed), plus 7 and 13 through `J3_SEEDS`. The seed reaches the SFT stage: metrics.json records 7 and 13.
- **SFT:** 21 steps (3 epochs) on the pass-1 SFT set of 55 examples (6,168 tokens).
- **Eval:** the held-out split.
  - CORE and GSM8K: n = 200 each.
  - HumanEval: 164.
  - MBPP: 200.
  - bash: 6.
  - Bash#: 5.

**Sessions** (g6e.xlarge with one L40S, us-west-2; measured rate about USD 1.89 per hour):

| Session | Seeds | Spend (USD) |
|---|---|---|
| `pass1-20261201T032618Z-9108cb8` | 42 | 2.65 |
| `pass1-20261201T052410Z-7816b15` | 7, 13 | 4.77 (also carries the D3 rerun) |

## CORE by arm and seed

| Arm | s42 | s7 | s13 | Mean | Delta vs default |
|---|---|---|---|---|---|
| default | 0.270 | 0.260 | 0.245 | 0.258 | — |
| jepa λ1 | 0.240 | 0.245 | 0.220 | 0.235 | −0.023 |
| jepa λ2 | 0.270 | 0.265 | 0.285 | 0.273 | +0.015 |
| jepa λ4 | 0.275 | 0.260 | 0.285 | 0.273 | +0.015 |

Paired by seed (s42, s7, s13), against default:

| Arm | s42 | s7 | s13 |
|---|---|---|---|
| λ1 | −0.030 | −0.015 | −0.025 |
| λ2 | 0.000 | +0.005 | +0.040 |
| λ4 | +0.005 | 0.000 | +0.040 |

**GSM8K** is 0.000–0.010 on every arm and seed: at most 2 of 200, so there is no signal.

## Wall time and cost per variant (mean of 3 seeds)

| Arm | SFT (s) | Eval (s) | Cost per seed (USD) |
|---|---|---|---|
| default | 49 | 844 | 0.47 |
| jepa λ1 | 19 | 944 | 0.51 |
| jepa λ2 | 17 | 917 | 0.49 |
| jepa λ4 | 17 | 1,234 | 0.66 |

The default SFT mean includes two cold starts: s42 ran first in session 1 (64 s), and s7 ran first in session 2 (72 s). Warm, default SFT takes 11 s.

The JEPA SFT overhead is small in absolute terms at this size: under 10 s per run.

Cost is wall × the measured rate. It excludes session setup: about 6–8 min per session, shared by all arms.

## JEPA loss (seed 42)

| Lambda | Initial | Final |
|---|---|---|
| 1 | 0.160 | 0.028 |
| 2 | 0.160 | 0.017 |
| 4 | 0.160 | 0.011 |

The token loss ends between 0.23 and 0.37 on all arms. That is the same range as default (0.23–0.31).

## Non-passes, classified

| Item | Classification |
|---|---|
| No significant CORE delta | **Underpowered design, not a defect.** 21 SFT steps on 55 examples barely move a 149M model. CORE n = 200 gives one run a standard error of about 0.031. A real test needs more SFT data and steps, and a larger eval n. |
| GSM8K, HumanEval, MBPP, bash and Bash# at about 0 | **Model size, expected.** Pass-1 scale (149M parameters). It is the same on the P1 baseline (docs/report-cloud-validation.md). |
| todo score is None | **No rows.** The pass-1 held-out set has no todo rows (todo_n = 0). |
| λ4 eval about 35% slower (1,234 s against 844 s) | **Observed, cause not measured.** It shows on all three seeds. Eval code and settings are identical across arms, so the likely cause is longer generations (max_new_tokens 256). The generation lengths were not recorded. |
| `s2_domain_pass_rate_sft` 0.5 on default s7, 0 elsewhere | **Noise.** It is an n = 2 smoke check. |

## Recommendation

- Keep `SFT_IMPL=jepa` as a swappable option. The default stays `default`.
- Do not adopt a lambda on this evidence.
- If the owner wants a decision-grade comparison, run it at real SFT size with CORE n ≥ 1,000, and at least λ1 against default. That needs a separate spend approval.
