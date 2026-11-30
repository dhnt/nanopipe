---
id: 95ebfb8db69a
kind: feature
title: 'J2: sft implementation jepa (SFT_IMPL=jepa)'
seq: 34
status: done
priority: p2
labels:
    - nanopipe
    - jepa
created: 2026-11-30T04:01:30.04104Z
assignee: claude-opus5.5
sprint: 758
sprint_id: dc94e64d-1887-5ef9-a67b-c72e2d85cdc1
sprint_title: 'nanopipe: LLM-JEPA as a swappable SFT implementation'
closed: 2026-11-30T11:44:19.603379Z
closed_by: claude-opus5.5
---

Add implementations.jepa = 06-sft-jepa.bsh to the sft entry in stages/stages.yaml. Loss: next-token CE + SFT_JEPA_LAMBDA x (1 - cosine(Enc(text), Enc(code))). Enc = the last-layer hidden state at the last token, read with the lm_head pre-hook that src/nanopipe/rm/model.py already uses. MVP is k = 0, so the predictor is the identity: no [PRED] tokens, because the nanochat special-token list is fixed. Two forward passes, one on the text with the CE loss and one on the code for Enc. The attention-mask single pass is out because the pinned nanochat attention is always causal (gpt.py:110), and JEPA-loss dropout is out with it. Key: SFT_JEPA_LAMBDA (default 1). Same outputs as the default sft (checkpoint, metrics.json with both loss terms, DONE). Tiny-profile test. shapeware/sft gets a new feature and new assertions for the variant; cert x3 and mutate all killed; existing assertions unchanged. The registry is a shared layer, so gate on all 15 surfaces, not only sft. Not in MVP: k > 0, JEPA dropout, the mask pass. Depends on: J1.
Spec: docs/plan-jepa.md (owner review 2026-11-30: rulings applied). Rod not fish: composition stays in stages/stages.yaml, glue in Bash#, Python only inside stage fences; no core edit. Never edit an existing shapeware assertion; new behaviour gets new numbered assertions. Venue: dev box CPU tiny profile for code and tests; GPU or cloud runs only with the owner's go. Common rules: start from origin/main; commit trailers Sprint: #758, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.
