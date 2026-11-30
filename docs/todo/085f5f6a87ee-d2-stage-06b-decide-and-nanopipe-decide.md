---
id: 085f5f6a87ee
kind: feature
title: 'D2: Stage 06b-decide and nanopipe decide'
seq: 38
status: todo
priority: p2
labels:
    - nanopipe
    - decide
created: 2026-11-30T04:10:32.371413Z
sprint: 759
sprint_id: e03b1ca7-3b46-5c46-a335-897eaba15fba
sprint_title: 'nanopipe: typed-decision (System One) side stage'
---

Registry side stage decide (06b), reading the SFT checkpoint or INIT_FROM; DECIDE_IMPL=cosine (default, last-token pooled question and option spans, scaled cosine) and marker (option-marker scorer); DECIDE_BACKBONE selects the backbone; soft cross-entropy; temperature per (type, option count) fit on held-out rows. Metrics: accuracy, Brier, ECE (15 bins), decision flips under option permutation. `nanopipe decide --profile P --json` answers a question from stdin. Tiny-profile test; new shapeware surface decide (spec, contract, cert x3, mutate all killed). Depends on: D1.
Spec: docs/plan-decide.md (backlog: owner review before start). Rod not fish: composition in stages/stages.yaml, glue in Bash#, Python only inside stage fences; no core edit. Never train on outputs of a closed decision product; never edit an existing shapeware assertion. Venue: dev box CPU tiny profile for code and tests; GPU or cloud runs only with the owner's go. Common rules: start from origin/main; commit trailers Sprint: #759, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.
