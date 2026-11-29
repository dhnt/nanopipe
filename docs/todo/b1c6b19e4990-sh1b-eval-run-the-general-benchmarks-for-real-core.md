---
id: b1c6b19e4990
kind: feature
title: 'SH1b: Eval: run the general benchmarks for real (CORE, GSM8K, HumanEval, MBPP)'
seq: 25
status: done
priority: p1
labels:
    - nanopipe
    - shapeware
created: 2026-11-29T15:18:12.92763Z
assignee: codex-gpt6-astra
sprint: 750
sprint_id: f4ffc26c-98a7-5e48-b7dc-5f8e06198782
sprint_title: 'nanopipe: small frontier-shaped LLM pipeline in Bash#'
closed: 2026-11-29T16:10:17.644649Z
closed_by: claude-opus5.5
---

Surfaces: shapeware/eval (spec and contract), src/nanopipe/stages/eval.py, src/nanopipe/eval/*.
Goal: the pass-1 report needs real benchmark deltas. Today the general suites in the eval stage do not actually run.
- Implement the eval spec's tbd feature for the general benchmarks: when EVAL_GENERAL names them, run CORE (nanochat core_eval), GSM8K, HumanEval and MBPP on the checkpoint, capped by EVAL_GENERAL_LIMIT, and record per-suite scores in metrics.json. A suite that cannot run (data not cached, no network) is recorded as skipped with the reason, never silently zero.
- Datasets: only the R0-cleared revisions in THIRD_PARTY.md; HumanEval and MBPP stay eval-only. Cache downloads under NANOPIPE_HOME; on the tiny profile use a tiny committed sample (a few items per suite) so tests stay offline and fast.
- Generated code for HumanEval/MBPP runs only in the sandbox runner (oci backend; local backend only for tests, marked unsafe), never in the eval process.
- The todo/sprint suite stays blocked by bashy issue 47152899 (fresh-HOME self-clone); keep it skipped with that reason. KI-2 (temp HOME leak) was fixed on main in dfc1adf: close it in SKILL.md and add an assertion that no np-home-* folder remains after an evaluation.
Part of SH1 (9c029a5d, phase 2, shaping round 1). The owner accepted all 15 specs as written (docs/owner-review-l1.md, gate 1 passed). This is a SHAPING pass on an existing app:
1. Spec first: add or adjust features in the surface's features.yaml and new numbered assertions in CONTRACT.md for the behaviour you add; `bashy conform spec check` stays clean. Never edit or delete an existing assertion; a needed change to one is reported to the conductor.
2. Then source, with the judge in the loop. The surface's cert (3 runs, no noisy assertion) and mutate (every mutant killed) must pass on the tiny CPU profile with BASHY_HINTS=off, for every surface you touch. Commit the sealed evidence beside the spec.
3. `uv run --no-sync python -m pytest -q -m "not slow"` and tests/test_chain.py pass.
Venue: this machine, CPU, tiny profile only. No GPU, no large downloads.
Report: commits, the features and assertions added, cert/mutate numbers per surface, and any bashy shapeware or conform defect (stop and tell the conductor if one blocks you or a missing feature would clearly speed you up).
Common rules: start from origin/main; commit trailers Sprint: #750, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.

## Conductor review 1 (2026-11-29 ~07:45 PST): one fix before acceptance

Integrated on main as 2d5f938; the benchmarks work, and cert PASS 3 runs with no noisy assertion was reproduced.
But acceptance requires EVERY mutant killed, and your own evidence/eval-mutate.log shows `SURVIVED cli E-17/exit` (24 killed, 1 survived). The conductor reproduced that survivor.
E-17 (`test -z "$(find "$TMPDIR" -name 'np-home-*' -print)"`) does not observe anything when TMPDIR is empty or unset in the judge's fresh HOME (find then searches elsewhere or errors silently), so flipping its exit expectation goes unnoticed. Make the assertion observe the real location (for example, point TMPDIR at a known folder in the assertion setup and check both that an evaluation ran and that no np-home-* folder remains there), then rerun mutate until it reports 0 survivors. Commit the new sealed evidence. Do not change E-01..E-16.
