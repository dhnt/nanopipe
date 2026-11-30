---
id: 8c76777b5e36
kind: feature
title: 'J1: Paired-view (text, code) data for SFT'
seq: 33
status: done
priority: p2
labels:
    - nanopipe
    - jepa
created: 2026-11-30T04:01:29.722359Z
assignee: claude-opus5.5
sprint: 758
sprint_id: dc94e64d-1887-5ef9-a67b-c72e2d85cdc1
sprint_title: 'nanopipe: LLM-JEPA as a swappable SFT implementation'
closed: 2026-11-30T11:03:22.278885Z
closed_by: claude-opus5.5
---

Build pairs.jsonl rows {text, code, source} from the trajectories stage (task description -> the verified command or Bash# that solved it) and GSM8K train (question -> worked answer). Decontaminate against every eval set; record counts per source in metrics.json; commit a tiny sample for offline tests. Depends on: J0.
Spec: docs/plan-jepa.md (owner review 2026-11-30: rulings applied). Rod not fish: composition stays in stages/stages.yaml, glue in Bash#, Python only inside stage fences; no core edit. Never edit an existing shapeware assertion; new behaviour gets new numbered assertions. Venue: dev box CPU tiny profile for code and tests; GPU or cloud runs only with the owner's go. Common rules: start from origin/main; commit trailers Sprint: #758, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.
