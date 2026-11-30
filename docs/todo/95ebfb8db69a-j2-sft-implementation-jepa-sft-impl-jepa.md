---
id: 95ebfb8db69a
kind: feature
title: 'J2: sft implementation jepa (SFT_IMPL=jepa)'
seq: 34
status: todo
priority: p2
labels:
    - nanopipe
    - jepa
created: 2026-11-30T04:01:30.04104Z
sprint: 758
sprint_id: dc94e64d-1887-5ef9-a67b-c72e2d85cdc1
sprint_title: 'nanopipe: LLM-JEPA as a swappable SFT implementation'
---

Add implementations.jepa = 06-sft-jepa.bsh to the sft entry in stages/stages.yaml. Loss: next-token CE + SFT_JEPA_LAMBDA x (1 - cosine(Pred(Enc(text)), Enc(code))), Enc = last-layer hidden state at the last token, Pred = the same model with SFT_JEPA_K appended [PRED] tokens (k=0 identity); one extra combined forward pass with an additive attention mask; optional SFT_JEPA_DROPOUT. Same outputs as the default sft (checkpoint, metrics.json with both loss terms, DONE). Tiny-profile test; shapeware/sft: new feature + new assertions for the variant, cert x3 and mutate all killed, existing assertions unchanged. Depends on: J1.
Spec: docs/plan-jepa.md (Sprint 758, backlog: owner review before start). Rod not fish: composition stays in stages/stages.yaml, glue in Bash#, Python only inside stage fences; no core edit. Never edit an existing shapeware assertion; new behaviour gets new numbered assertions. Venue: dev box CPU tiny profile for code and tests; GPU or cloud runs only with the owner's go. Common rules: start from origin/main; commit trailers Sprint: #758, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.
