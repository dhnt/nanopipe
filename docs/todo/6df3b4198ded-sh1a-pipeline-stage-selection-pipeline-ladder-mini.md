---
id: 6df3b4198ded
kind: feature
title: 'SH1a: Pipeline: stage selection (PIPELINE ladder minimal..full, STAGES, INIT_FROM) + CLI fixes'
seq: 24
status: todo
priority: p1
labels:
    - nanopipe
    - shapeware
created: 2026-11-29T15:18:12.64912Z
sprint: 750
sprint_id: f4ffc26c-98a7-5e48-b7dc-5f8e06198782
sprint_title: 'nanopipe: small frontier-shaped LLM pipeline in Bash#'
---

Surfaces: shapeware/pipeline (spec and contract), src/nanopipe/core.py, cli.py, stages/stages.yaml, dag.md, profiles/*.env, tools/gpu-host/smoke-run.ps1 (stage list only).

A. Stage selection (owner request 2026-11-29). Two independent axes: the existing profiles set SIZE (tiny, smoke, pass1, target); a new key sets WHICH STAGES run.
- `PIPELINE` key, a ladder (default `full`):
  minimal   = data, tokenizer, pretrain                (a base model; measured minimum: pretrain needs data + tokenizer)
  chat      = minimal + sft                              (midtrain optional: add it with STAGES)
  aligned   = chat + trajectories, rm, dpo
  reasoning = aligned + rlvr
  full      = reasoning + longctx, agent-rl, distill, release   (today's chain)
  `eval` may be added to any rung (it reads the last checkpoint).
- `STAGES=a,b,c` (comma list, pipeline order) overrides the rung when set.
- Inputs become dynamic: each selected checkpoint stage reads from the NEAREST EARLIER SELECTED checkpoint stage (example: chat without midtrain -> sft reads pretrain; reasoning without dpo -> rlvr reads rm's policy). Side-stage data dependencies (sft/rm/dpo read trajectories outputs when present) stay as they are.
- `INIT_FROM=<run dir>` lets the first selected training stage start from an existing checkpoint (post-training only, or RL only).
- Refusal, exit 2 with the reason on stderr: an unknown stage name, a list out of pipeline order, a training stage with no earlier checkpoint and no INIT_FROM, tokenizer without data.
- `nanopipe stages [--profile P] [--json]` shows the EFFECTIVE chain (name, number, input) for the profile and environment; `status` covers only the selected stages. The dag runs only selected stages (a `chain` target or a documented loop over `nanopipe stages --json` is fine; keep `bashy dag --list` meaningful). The GPU-host runner reads the stage list from `nanopipe stages --json` instead of its hard-coded list.
- Tests: every rung on the tiny profile runs end to end (extend tests/test_chain.py or add a parametrised test); the input-resolution rules; each refusal.
A2. Make the chat rung real (conductor finding 2026-11-29): today stage 06 (sft) REQUIRES the trajectories output and refuses with zero passing trajectories, so `chat` would drag in the teacher and the sandbox. Change sft so trajectories are optional: when 05a did not run (or has no passing episodes), train on the general mix alone and record `examples_trajectories: 0` plus the reason. Add an sft assertion for it (shapeware/sft is then a second surface you touch: cert + mutate it too). The `aligned` rung keeps trajectories.
B. CLI fixes from the pipeline spec's known issues: KI-1 (run data/tokenizer without a manifest prints a raw system error -> a clear refusal), KI-2 (tiny data on an empty home), KI-3 (one rule for relative or unset NANOPIPE_HOME across commands), KI-4 + feature side-stage-status (05a in stages and status). Close each KI in SKILL.md when fixed.
Part of SH1 (9c029a5d, phase 2, shaping round 1). The owner accepted all 15 specs as written (docs/owner-review-l1.md, gate 1 passed). This is a SHAPING pass on an existing app:
1. Spec first: add or adjust features in the surface's features.yaml and new numbered assertions in CONTRACT.md for the behaviour you add; `bashy conform spec check` stays clean. Never edit or delete an existing assertion; a needed change to one is reported to the conductor.
2. Then source, with the judge in the loop. The surface's cert (3 runs, no noisy assertion) and mutate (every mutant killed) must pass on the tiny CPU profile with BASHY_HINTS=off, for every surface you touch. Commit the sealed evidence beside the spec.
3. `uv run --no-sync python -m pytest -q -m "not slow"` and tests/test_chain.py pass.
Venue: this machine, CPU, tiny profile only. No GPU, no large downloads.
Report: commits, the features and assertions added, cert/mutate numbers per surface, and any bashy shapeware or conform defect (stop and tell the conductor if one blocks you or a missing feature would clearly speed you up).
Common rules: start from origin/main; commit trailers Sprint: #750, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.
