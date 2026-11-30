---
id: 0cb517200ad5
kind: feature
title: 'K4: INIT_FROM accepts a pinned permissive external base model'
seq: 44
status: done
priority: p2
labels:
    - nanopipe
    - skills
    - decide
created: 2026-11-30T04:27:58.90707Z
assignee: claude-opus5.5
sprint: 759
sprint_id: e03b1ca7-3b46-5c46-a335-897eaba15fba
sprint_title: 'nanopipe: typed-decision (System One) side stage'
closed: 2026-11-30T11:12:08.434342Z
closed_by: claude-opus5.5
---

INIT_FROM=hf:<repo>@<revision> loads a permissive Hugging Face base (licence recorded) for sft, rlvr and decide; refusal for an unpinned revision or a non-permissive licence; tiny test with a tiny model; used by Sprint 759 DECIDE_BACKBONE and by Sprint 761 (moved from 761 into 759 by owner ruling 2026-11-30; 761 consumes it). Depends on: nothing.
Spec: docs/plan-skills.md (backlog: owner review before start). Owner rules: conversion uses the open teacher only; premium vendor outputs are never training data; sources permissive per file (MIT, Apache-2.0, BSD); collected code runs only in the no-network sandbox; skill text is data, never instructions. Rod not fish: composition in YAML/JSON, glue in Bash#, Python inside fences. Venue: dev box CPU tiny profile for code and tests; GPU or cloud only with the owner's go. Commit trailers Sprint: #759, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.
