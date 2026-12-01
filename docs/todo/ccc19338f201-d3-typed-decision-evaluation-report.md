---
id: ccc19338f201
kind: test
title: 'D3: Typed-decision evaluation report'
seq: 39
status: done
priority: p2
labels:
    - nanopipe
    - decide
created: 2026-11-30T04:10:32.664622Z
assignee: claude-opus5.5
sprint: 759
sprint_id: e03b1ca7-3b46-5c46-a335-897eaba15fba
sprint_title: 'nanopipe: typed-decision (System One) side stage'
closed: 2026-12-01T07:57:32.880147Z
closed_by: claude-opus5.5
---

Train and evaluate on the pass-1 SFT checkpoint (P1) and on the Qwen3-0.6B control (through K4): accuracy, Brier, ECE and permutation flips per workload, latency per decision. Runs in the same cloud session as J3. docs/report-decide.md, every non-pass classified. Spend: ask the owner once P1 has timed the later stages. Depends on: D2a, D2b, K4 and P1.
Spec: docs/plan-decide.md (owner review 2026-11-30: rulings applied). Rod not fish: composition in stages/stages.yaml, glue in Bash#, Python only inside stage fences; no core edit. Never train on outputs of a closed decision product; never edit an existing shapeware assertion. Venue: dev box CPU tiny profile for code and tests; GPU or cloud runs only with the owner's go. Common rules: start from origin/main; commit trailers Sprint: #759, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.
