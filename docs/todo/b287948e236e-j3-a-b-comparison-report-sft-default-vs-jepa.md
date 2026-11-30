---
id: b287948e236e
kind: test
title: 'J3: A/B comparison report, SFT default vs jepa'
seq: 35
status: todo
priority: p2
labels:
    - nanopipe
    - jepa
created: 2026-11-30T04:01:30.356146Z
sprint: 758
sprint_id: dc94e64d-1887-5ef9-a67b-c72e2d85cdc1
sprint_title: 'nanopipe: LLM-JEPA as a swappable SFT implementation'
---

From one pass-1 checkpoint (INIT_FROM the longctx run): SFT default vs SFT_IMPL=jepa at 2-3 (lambda, k) settings, e.g. (1,1), (2,3), (2,0); then eval on the domain sets and GSM8K. Report docs/report-jepa.md: deltas with seeds, wall time and cost per variant, every non-pass classified. Venue and spend: owner decision when this starts. Depends on: J2 and the pass-1 run.
Spec: docs/plan-jepa.md (Sprint 758, backlog: owner review before start). Rod not fish: composition stays in stages/stages.yaml, glue in Bash#, Python only inside stage fences; no core edit. Never edit an existing shapeware assertion; new behaviour gets new numbered assertions. Venue: dev box CPU tiny profile for code and tests; GPU or cloud runs only with the owner's go. Common rules: start from origin/main; commit trailers Sprint: #758, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.
