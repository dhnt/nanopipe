---
id: ad6fb34c1017
kind: doc
title: 'J0: Licence and data record for LLM-JEPA'
seq: 32
status: done
priority: p2
labels:
    - nanopipe
    - jepa
created: 2026-11-30T04:01:29.327616Z
assignee: claude-opus5.5
sprint: 758
sprint_id: dc94e64d-1887-5ef9-a67b-c72e2d85cdc1
sprint_title: 'nanopipe: LLM-JEPA as a swappable SFT implementation'
closed: 2026-11-30T10:44:51.788663Z
closed_by: claude-opus5.5
---

Pin galilai-group/llm-jepa (commit, Apache-2.0) in THIRD_PARTY.md as a fence source. The paper text is CC BY-NC-SA 4.0: cite it, never copy its text. Clear or exclude each pair source: trajectories (ours), GSM8K train (as recorded in R0), NL-RX and Spider only if their terms allow training use. Depends on: nothing.
Spec: docs/plan-jepa.md (owner review 2026-11-30: rulings applied). Rod not fish: composition stays in stages/stages.yaml, glue in Bash#, Python only inside stage fences; no core edit. Never edit an existing shapeware assertion; new behaviour gets new numbered assertions. Venue: dev box CPU tiny profile for code and tests; GPU or cloud runs only with the owner's go. Common rules: start from origin/main; commit trailers Sprint: #758, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.
