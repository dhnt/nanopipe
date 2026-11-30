---
id: 71ee122a1897
kind: feature
title: 'D1: Typed-decision data (decisions.jsonl)'
seq: 37
status: todo
priority: p2
labels:
    - nanopipe
    - decide
created: 2026-11-30T04:10:32.075007Z
sprint: 759
sprint_id: e03b1ca7-3b46-5c46-a335-897eaba15fba
sprint_title: 'nanopipe: typed-decision (System One) side stage'
---

Rows {state, type: choice|score|yesno, question, options or levels, label, source}. Sources: verifier-labelled domain decisions from the sandbox (does this command do the task; is it safe to run; which todo status fits; how complete is this change), local-teacher labels kept only when they agree with gold under two option orders, public classification sets only where D0 clears them. Held-out split by workload; decontaminated against eval sets; counts per source and type in metrics.json; tiny committed sample. Depends on: D0.
Spec: docs/plan-decide.md (backlog: owner review before start). Rod not fish: composition in stages/stages.yaml, glue in Bash#, Python only inside stage fences; no core edit. Never train on outputs of a closed decision product; never edit an existing shapeware assertion. Venue: dev box CPU tiny profile for code and tests; GPU or cloud runs only with the owner's go. Common rules: start from origin/main; commit trailers Sprint: #759, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.
