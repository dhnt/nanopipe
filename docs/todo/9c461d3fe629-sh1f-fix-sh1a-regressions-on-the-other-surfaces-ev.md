---
id: 9c461d3fe629
kind: bug
title: 'SH1f: Fix SH1a regressions on the other surfaces (eval run, rlvr home/message) + all-15 gate'
seq: 30
status: done
priority: p1
labels:
    - nanopipe
    - shapeware
created: 2026-11-29T18:46:03.22002Z
assignee: codex-gpt6-sol
sprint: 750
sprint_id: f4ffc26c-98a7-5e48-b7dc-5f8e06198782
sprint_title: 'nanopipe: small frontier-shaped LLM pipeline in Bash#'
closed: 2026-11-29T19:48:15.426114Z
closed_by: claude-opus5.5
---

Regression fix after SH1a (root cause recorded by the conductor, 2026-11-29 ~11:00 PST). SH1a's new Bash# CLI and home rule were certified only on shapeware/pipeline and shapeware/sft; its change touches every surface. Reproduced on main (contract run from each surface folder, --path set to the repo root and the surface folder, BASHY_HINTS=off):
- eval E-01, E-05..E-17: `nanopipe run eval` refuses with "nanopipe: unknown stage: eval". eval must run on its own and be addable to any rung (SH1a section A). PRODUCT DEFECT: fix in the CLI or registry.
- rlvr F-01..F-03: the refusal now appends a path ("missing input DONE: <path>"); the check paths resolve to /runs/... (an empty home inside the contract steps). PRODUCT DEFECT (home rule or message): restore the old message form and home resolution for these calls.
- data F-03, F-05; tokenizer F-03, F-05; pretrain F-03: INTENDED behaviour change from SH1a's KI fixes (tiny data works on an empty home, so status shows done; tokenizer gives a clear refusal instead of the raw system error). Do NOT edit these assertions. Make the list of exact assertion changes needed, with the old and new expected output, and stop for the owner's approval; the conductor relays it.
- trajectories: check F-03 on your venue (SH1e saw it fail at 7b7f584); fix if it is a product defect.
Acceptance: every surface (all 15) passes `bashy conform run` on the tiny profile, then cert 3 runs with no noisy assertion; mutate for any surface whose source you changed; tests pass. Add a test that every registered stage can be run alone with `nanopipe run <stage>` (eval included) so this cannot regress unseen.
Common rules: start from origin/main; commit trailers Sprint: #750, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials. Finish within 40 minutes of runtime; the owner's pause starts at 1:00 PM PST.
