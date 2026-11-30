---
id: ccc19338f201
kind: test
title: 'D3: Typed-decision evaluation report'
seq: 39
status: todo
priority: p2
labels:
    - nanopipe
    - decide
created: 2026-11-30T04:10:32.664622Z
sprint: 759
sprint_id: e03b1ca7-3b46-5c46-a335-897eaba15fba
sprint_title: 'nanopipe: typed-decision (System One) side stage'
---

Train and evaluate on the pass-1 SFT checkpoint and on the Qwen3-0.6B control: accuracy, Brier, ECE and permutation flips per workload, latency per decision. docs/report-decide.md, every non-pass classified. Venue and spend: owner decision when this starts. Depends on: D2 and the pass-1 run.
Spec: docs/plan-decide.md (backlog: owner review before start). Rod not fish: composition in stages/stages.yaml, glue in Bash#, Python only inside stage fences; no core edit. Never train on outputs of a closed decision product; never edit an existing shapeware assertion. Venue: dev box CPU tiny profile for code and tests; GPU or cloud runs only with the owner's go. Common rules: start from origin/main; commit trailers Sprint: #759, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.
