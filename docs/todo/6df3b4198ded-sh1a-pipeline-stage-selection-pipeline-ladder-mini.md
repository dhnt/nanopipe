---
id: 6df3b4198ded
kind: feature
title: 'SH1a: Pipeline: stage selection (PIPELINE ladder minimal..full, STAGES, INIT_FROM) + CLI fixes'
seq: 24
status: done
priority: p1
labels:
    - nanopipe
    - shapeware
created: 2026-11-29T15:18:12.64912Z
assignee: codex-gpt6-sol
sprint: 750
sprint_id: f4ffc26c-98a7-5e48-b7dc-5f8e06198782
sprint_title: 'nanopipe: small frontier-shaped LLM pipeline in Bash#'
closed: 2026-11-29T17:59:02.33091Z
closed_by: claude-opus5.5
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
C. A reusable rod, not a fish (owner, 2026-11-29): the pipeline must be reconfigurable for future algorithms; stages can be added, skipped or swapped without editing core code.
- Declarative registry: `stages/stages.yaml` describes every stage: name, order, kind (data | tokenizer | checkpoint | side), what it consumes (a checkpoint, data, tokenizer, named side outputs such as trajectories pairs) and what it produces, plus its stage file. Ladder rungs (minimal..full) live in a data file (e.g. `stages/pipelines.yaml`), not in code. core.py resolves inputs from the registry only.
- Swappable implementations: a stage may register several implementations; `<STAGE>_IMPL=<name>` selects one per run (e.g. `RLVR_IMPL=dapo`), defaulting to today's code, recorded in metrics.json (`impl`). Ship today's algorithms as the default implementations; do not write new algorithms in this story.
- INIT_FROM for ANY single stage: `STAGES=<stage> INIT_FROM=<run dir>` runs any checkpoint-consuming stage alone from that checkpoint (same tokenizer required; refuse with exit 2 when the tokenizer or model config does not match). Test every checkpoint stage alone this way on the tiny profile.
- Adding a stage needs no core edit: a stage file + a registry entry (+ an optional module). Test: a test adds a dummy checkpoint stage through a temporary registry, runs it inside a chain between two existing stages, and runs the chain again with it skipped.
- docs/extending.md: how to add a stage, swap an implementation, skip stages, start from a checkpoint; keep it short and concrete.
D. Composition is data + Bash#, not hard-coded (owner, 2026-11-29): nothing about WHICH stages exist, their order, inputs, ladder rungs or implementations may be hard-coded in Python.
- Declarative files (YAML or JSON): the stage registry (`stages/stages.yaml`), the ladder rungs (`stages/pipelines.yaml`), and the implementations each stage offers.
- Orchestration in Bash#: one script (e.g. `stages/pipeline.bsh`) reads those files, applies PIPELINE / STAGES / INIT_FROM / <STAGE>_IMPL, resolves each selected stage's input, refuses impossible selections, and runs the stage files in order. `nanopipe stages`, `nanopipe chain` (or `run` over a selection) and the dag call this script; the GPU-host runner gets the list from it.
- Python stays inside each stage's own work (its ~~~py fence and src/nanopipe/stages/<stage>.py) plus small shared helpers (checkpoint I/O, metrics). core.py loses its hard-coded per-stage branches (pretrain/midtrain/longctx special cases); a stage that needs special input handling declares it in the registry.
- Acceptance adds: grep shows no stage name list or ladder in Python outside tests; adding the dummy stage in the test touches only YAML and a stage file.
E. All glue in Bash# (owner, 2026-11-29): glue, bridges and adapters are written in Bash#; Python (or any other language) appears only wrapped inside Bash# fences.
- The `nanopipe` command line becomes a Bash# script (the repo-root launcher), not src/nanopipe/cli.py: stages, run, chain, status, fixture, source, eval, chat, serve, stop dispatch from Bash#; where Python work is needed it is a fence or a stage file.
- Stage dispatch, profile loading and environment overrides, input resolution and DONE/refusal checks live in Bash# (stages/pipeline.bsh + stages/common.bsh); Python keeps only per-stage work and small helpers (checkpoint I/O, metrics writing) that the Bash# layer calls.
- The GPU-host runner (tools/gpu-host/smoke-run.ps1, smoke-setup.ps1) is replaced by Bash# scripts run with bashy.exe on the host (keep the safety rules: GPU event gate per stage, per-stage and total time caps, teacher on CPU, sandbox only on the gate machine with the marker-volume proof, no retry after a GPU event).
- Out of scope here (story SH1e, after SH1a and SH1b): the adapters inside stages (sandbox runner, teacher client, container/process wrappers in eval, rlvr, agent-rl, trajectories).
- Acceptance adds: src/nanopipe/cli.py removed (or reduced to helpers the Bash# CLI calls); tests drive the Bash# CLI; the tiny chain and every rung still pass.
B. CLI fixes from the pipeline spec's known issues: KI-1 (run data/tokenizer without a manifest prints a raw system error -> a clear refusal), KI-2 (tiny data on an empty home), KI-3 (one rule for relative or unset NANOPIPE_HOME across commands), KI-4 + feature side-stage-status (05a in stages and status). Close each KI in SKILL.md when fixed.
Part of SH1 (9c029a5d, phase 2, shaping round 1). The owner accepted all 15 specs as written (docs/owner-review-l1.md, gate 1 passed). This is a SHAPING pass on an existing app:
1. Spec first: add or adjust features in the surface's features.yaml and new numbered assertions in CONTRACT.md for the behaviour you add; `bashy conform spec check` stays clean. Never edit or delete an existing assertion; a needed change to one is reported to the conductor.
2. Then source, with the judge in the loop. The surface's cert (3 runs, no noisy assertion) and mutate (every mutant killed) must pass on the tiny CPU profile with BASHY_HINTS=off, for every surface you touch. Commit the sealed evidence beside the spec.
3. `uv run --no-sync python -m pytest -q -m "not slow"` and tests/test_chain.py pass.
Venue: this machine, CPU, tiny profile only. No GPU, no large downloads.
Report: commits, the features and assertions added, cert/mutate numbers per surface, and any bashy shapeware or conform defect (stop and tell the conductor if one blocks you or a missing feature would clearly speed you up).
Common rules: start from origin/main; commit trailers Sprint: #750, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.

## Conductor review 1 (2026-11-29 ~08:20 PST): finish after the 48-minute runtime cut

Your work is preserved in the WIP commit 946d6cf, and the conductor ran the suite there: 111 passed, 2 skipped. Done: the ladder, selection and refusals, INIT_FROM for any single stage with the tokenizer/model mismatch refusal, the dummy-stage registry test, pipeline KI-1..KI-4 closed, the Bash# launcher, the Bash# GPU-host scripts, docs/extending.md. Two items remain:
1. shapeware/sft F-03 now FAILS (`$.metric_keys: expected 12 items, got 14`): you added two sft metric keys, and F-03 is an EXISTING assertion you may not edit. Keep the key set as it was: report "trajectories optional" through the existing `examples_trajectories` value (0) and log.txt (the reason), not new top-level metric keys. If you think F-03 must change, stop and say why instead.
2. Commit sealed evidence: cert (3 runs, no noisy assertion) and mutate (every mutant killed) for shapeware/pipeline and shapeware/sft, with BASHY_HINTS=off. Shard mutate if one surface would take more than about 15 minutes.
Then commit (no wip prefix). Keep runs short: you have at most 48 minutes of runtime.

## Owner decision (2026-11-29 ~08:45 PST): pipeline spec v2 approved

The conflict you recorded in shapeware/pipeline/evidence/sh1a-blocked.md is resolved by the owner: revise EXACTLY the eight assertions P-01, P-02, P-04, P-12, P-13, P-15, P-26 and P-27 to the new behaviour:
- `stages` and `status` show the effective chain for the profile and selection, with trajectories (05a) listed;
- tiny `run data` works on an empty home;
- the dag has the `chain` target.
Record the change in SKILL.md under Decisions ("spec v2, owner approved 2026-11-29: the eight assertions above revised for stage selection"), and bump the spec version where the surface records one. Leave every other assertion as is.
Then produce sealed evidence for shapeware/pipeline: cert PASS over 3 runs with no noisy assertion, and mutate with every mutant killed (BASHY_HINTS=off). Remove sh1a-blocked.md and sh1a-inconclusive-cert.json once superseded. Commit (no wip prefix).
