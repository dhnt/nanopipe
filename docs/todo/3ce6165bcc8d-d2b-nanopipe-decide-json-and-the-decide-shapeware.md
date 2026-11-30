---
id: 3ce6165bcc8d
kind: feature
title: 'D2b: nanopipe decide --json and the decide shapeware surface'
seq: 46
status: done
priority: p2
labels:
    - nanopipe
    - decide
created: 2026-11-30T10:38:08.676076Z
assignee: claude-opus5.5
sprint: 759
sprint_id: e03b1ca7-3b46-5c46-a335-897eaba15fba
sprint_title: 'nanopipe: typed-decision (System One) side stage'
closed: 2026-11-30T12:22:58.525842Z
closed_by: claude-opus5.5
---

`nanopipe decide --profile P --json < question.json` answers one typed question with the D2a decider and prints the same JSON as the stage's eval (type, probabilities per option or level, the chosen answer). A new shapeware surface decide: spec, contract, cert x3 and mutate all killed; index.bsh check and coverage clean. Gate on all 15 existing surfaces plus decide. Split from D2 by owner ruling 2026-11-30. Depends on: D2a.
Spec: docs/plan-decide.md (owner review 2026-11-30: rulings applied). Rod not fish: glue in Bash#, Python only inside fences; no core edit. Never edit an existing shapeware assertion. Venue: dev box CPU tiny profile. Common rules: start from origin/main; commit trailers Sprint: #759, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.
