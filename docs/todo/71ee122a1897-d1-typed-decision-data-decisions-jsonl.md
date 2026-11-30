---
id: 71ee122a1897
kind: feature
title: 'D1: Typed-decision data (decisions.jsonl)'
seq: 37
status: done
priority: p2
labels:
    - nanopipe
    - decide
created: 2026-11-30T04:10:32.075007Z
assignee: claude-opus5.5
sprint: 759
sprint_id: e03b1ca7-3b46-5c46-a335-897eaba15fba
sprint_title: 'nanopipe: typed-decision (System One) side stage'
closed: 2026-11-30T11:03:57.272139Z
closed_by: claude-opus5.5
---

Rows {state, type: choice|score|yesno, question, options or levels, label, label_source, source}. Labels, by owner ruling 2026-11-30: (1) verifier-labelled yes/no from the sandbox (does this command do the task; is it safe to run); (2) public classification sets only where D0 clears them; (3) local-teacher labels kept only when the teacher gives the same answer under two option orders, used for questions with no gold answer (which todo status fits; how complete is this change). Every row records label_source (verifier, public, teacher-consistent). Held-out split by workload; decontaminated against the eval sets; counts per source, type and label_source in metrics.json; tiny committed sample. Depends on: D0.
Spec: docs/plan-decide.md (owner review 2026-11-30: rulings applied). Rod not fish: composition in stages/stages.yaml, glue in Bash#, Python only inside stage fences; no core edit. Never train on outputs of a closed decision product; never edit an existing shapeware assertion. Venue: dev box CPU tiny profile for code and tests; GPU or cloud runs only with the owner's go. Common rules: start from origin/main; commit trailers Sprint: #759, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.
