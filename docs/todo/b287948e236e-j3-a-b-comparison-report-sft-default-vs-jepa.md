---
id: b287948e236e
kind: test
title: 'J3: A/B comparison report, SFT default vs jepa'
seq: 35
status: done
priority: p2
labels:
    - nanopipe
    - jepa
created: 2026-11-30T04:01:30.356146Z
assignee: claude-opus5.5
sprint: 758
sprint_id: dc94e64d-1887-5ef9-a67b-c72e2d85cdc1
sprint_title: 'nanopipe: LLM-JEPA as a swappable SFT implementation'
closed: 2026-12-01T07:57:31.51635Z
closed_by: claude-opus5.5
---

From one pass-1 checkpoint (INIT_FROM the longctx run of P1): SFT default vs SFT_IMPL=jepa at k = 0 and lambda 1, 2 and 4, then eval on the domain sets and GSM8K. Runs in the same cloud session as D3 (one setup, warm cache, one spend approval). Report docs/report-jepa.md: deltas with seeds, wall time and cost per variant, every non-pass classified. Spend: ask the owner once P1 has timed sft at pass-1 size. Depends on: J2 and P1.
Spec: docs/plan-jepa.md (owner review 2026-11-30: rulings applied). Rod not fish: composition stays in stages/stages.yaml, glue in Bash#, Python only inside stage fences; no core edit. Never edit an existing shapeware assertion; new behaviour gets new numbered assertions. Venue: dev box CPU tiny profile for code and tests; GPU or cloud runs only with the owner's go. Common rules: start from origin/main; commit trailers Sprint: #758, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.
