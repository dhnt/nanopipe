---
id: 98ee2c8980dc
kind: task
title: 'SH1c: Spec housekeeping after the smoke run and round 1'
seq: 26
status: done
priority: p1
labels:
    - nanopipe
    - shapeware
created: 2026-11-29T15:18:13.188102Z
assignee: claude-sonnet5.5
sprint: 750
sprint_id: f4ffc26c-98a7-5e48-b7dc-5f8e06198782
sprint_title: 'nanopipe: small frontier-shaped LLM pipeline in Bash#'
closed: 2026-11-29T19:47:48.616543Z
closed_by: claude-opus5.5
---

Runs AFTER SH1a and SH1b are accepted. Surfaces: all of shapeware/*/ (SKILL.md, features.yaml, known issues only; no contract assertion changes unless a stale one is reported to the conductor first).
- Close stale known issues and tbd features: data/tokenizer/pretrain KI-1 (smoke values were unobserved: the smoke run has now run, docs/report-phase1.md), KI-2 (runbooks not found: they ship with bashy, `bashy kb show shapeware-lift-app`; record what was missing if they really were not reachable), KI-3 (single implementation: keep open as a note if still true); pipeline feature env-overrides (implemented and asserted?); any other entry the round-1 work resolved.
- Record the smoke-profile observations (per-stage wall time on the GPU host, from docs/report-phase1.md) in each stage SKILL.md venue section.
- `bashy --bashsharp shapeware/index.bsh check` and `coverage` clean; every touched surface still passes cert.
Part of SH1 (9c029a5d, phase 2, shaping round 1). The owner accepted all 15 specs as written (docs/owner-review-l1.md, gate 1 passed). This is a SHAPING pass on an existing app:
1. Spec first: add or adjust features in the surface's features.yaml and new numbered assertions in CONTRACT.md for the behaviour you add; `bashy conform spec check` stays clean. Never edit or delete an existing assertion; a needed change to one is reported to the conductor.
2. Then source, with the judge in the loop. The surface's cert (3 runs, no noisy assertion) and mutate (every mutant killed) must pass on the tiny CPU profile with BASHY_HINTS=off, for every surface you touch. Commit the sealed evidence beside the spec.
3. `uv run --no-sync python -m pytest -q -m "not slow"` and tests/test_chain.py pass.
Venue: this machine, CPU, tiny profile only. No GPU, no large downloads.
Report: commits, the features and assertions added, cert/mutate numbers per surface, and any bashy shapeware or conform defect (stop and tell the conductor if one blocks you or a missing feature would clearly speed you up).
Common rules: start from origin/main; commit trailers Sprint: #750, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.
