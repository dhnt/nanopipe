---
id: 085f5f6a87ee
kind: feature
title: 'D2a: Stage 06b-decide (cosine head, calibration, metrics)'
seq: 38
status: done
priority: p2
labels:
    - nanopipe
    - decide
created: 2026-11-30T04:10:32.371413Z
assignee: claude-opus5.5
sprint: 759
sprint_id: e03b1ca7-3b46-5c46-a335-897eaba15fba
sprint_title: 'nanopipe: typed-decision (System One) side stage'
closed: 2026-11-30T11:35:14.328872Z
closed_by: claude-opus5.5
---

Registry side stage decide (06b), reading the SFT checkpoint or INIT_FROM. DECIDE_IMPL is the swap key, with one implementation in MVP: cosine (last-token pooled question and option spans, scaled cosine; pooling reuses the hook in src/nanopipe/rm/model.py). DECIDE_BACKBONE picks the backbone (our checkpoint by default; hf:<repo>@<rev> through K4). Soft cross-entropy; temperature per (type, option count) fit on held-out rows. Metrics: accuracy, Brier, ECE (15 bins), decision flips under option permutation. Tiny-profile test. The registry is a shared layer: gate on all 15 surfaces. Not in MVP: the marker head (owner ruling 2026-11-30). The CLI and the decide surface are D2b. Depends on: D1 and K4 (for the external backbone path only).
Spec: docs/plan-decide.md (owner review 2026-11-30: rulings applied). Rod not fish: composition in stages/stages.yaml, glue in Bash#, Python only inside stage fences; no core edit. Never train on outputs of a closed decision product; never edit an existing shapeware assertion. Venue: dev box CPU tiny profile for code and tests; GPU or cloud runs only with the owner's go. Common rules: start from origin/main; commit trailers Sprint: #759, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.
