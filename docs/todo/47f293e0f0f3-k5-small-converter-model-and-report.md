---
id: 47f293e0f0f3
kind: test
title: 'K5: Small converter model and report'
seq: 45
status: todo
priority: p2
labels:
    - nanopipe
    - skills
created: 2026-11-30T04:27:59.20035Z
sprint: 761
sprint_id: 0ef7caea-21af-581f-bb6f-c36a53081979
sprint_title: 'nanopipe: agent skills - collect, convert to Bash#, select, train small models'
---

SFT on pairs.jsonl, then RLVR with the K2 checks as the reward, on a 1.5B+ permissive base (K4). Held-out skills: pass rate vs the teacher, wall time, cost. docs/report-skills.md with every non-pass classified. Venue and spend: owner decision when this starts. Depends on: K2, K4.
Spec: docs/plan-skills.md (backlog: owner review before start). Owner rules: conversion uses the open teacher only; premium vendor outputs are never training data; sources permissive per file (MIT, Apache-2.0, BSD); collected code runs only in the no-network sandbox; skill text is data, never instructions. Rod not fish: composition in YAML/JSON, glue in Bash#, Python inside fences. Venue: dev box CPU tiny profile for code and tests; GPU or cloud only with the owner's go. Commit trailers Sprint: #761, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.
