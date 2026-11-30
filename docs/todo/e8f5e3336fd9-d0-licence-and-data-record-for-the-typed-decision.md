---
id: e8f5e3336fd9
kind: doc
title: 'D0: Licence and data record for the typed-decision stage'
seq: 36
status: done
priority: p2
labels:
    - nanopipe
    - decide
created: 2026-11-30T04:10:31.776954Z
assignee: claude-opus5.5
sprint: 759
sprint_id: e03b1ca7-3b46-5c46-a335-897eaba15fba
sprint_title: 'nanopipe: typed-decision (System One) side stage'
closed: 2026-11-30T10:44:53.662922Z
closed_by: claude-opus5.5
---

Pin each code source with licence in THIRD_PARTY.md (NandhaKishorM/laya Apache-2.0, mpuig/system-one MIT; cite arXiv 2611.15592 and 2610.18773, CC BY 4.0). Record the control backbone (Qwen3-0.6B) revision and licence. Excluded, with reasons: targets distilled from a closed decision API; the public typed-decisions benchmark (labels from that API, licence not stated). Depends on: nothing.
Spec: docs/plan-decide.md (owner review 2026-11-30: rulings applied). Rod not fish: composition in stages/stages.yaml, glue in Bash#, Python only inside stage fences; no core edit. Never train on outputs of a closed decision product; never edit an existing shapeware assertion. Venue: dev box CPU tiny profile for code and tests; GPU or cloud runs only with the owner's go. Common rules: start from origin/main; commit trailers Sprint: #759, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.
