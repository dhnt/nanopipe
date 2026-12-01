---
id: 47f293e0f0f3
kind: test
title: 'K5: Small converter model and report'
seq: 45
status: wontfix
priority: p2
labels:
    - nanopipe
    - skills
created: 2026-11-30T04:27:59.20035Z
sprint: 761
sprint_id: 0ef7caea-21af-581f-bb6f-c36a53081979
sprint_title: 'nanopipe: agent skills - collect, convert to Bash#, select, train small models'
closed: 2026-12-01T00:07:25.135622Z
---

SFT on pairs.jsonl, then RLVR with the K2 checks as the reward, on a 1.5B+ permissive base (K4). Held-out skills: pass rate vs the teacher, wall time, cost. docs/report-skills.md with every non-pass classified. Venue and spend: owner decision when this starts. Depends on: K2, K4.
Spec: docs/plan-skills.md (backlog: owner review before start). Owner rules: conversion uses the open teacher only; premium vendor outputs are never training data; sources permissive per file (MIT, Apache-2.0, BSD); collected code runs only in the no-network sandbox; skill text is data, never instructions. Rod not fish: composition in YAML/JSON, glue in Bash#, Python inside fences. Venue: dev box CPU tiny profile for code and tests; GPU or cloud only with the owner's go. Commit trailers Sprint: #761, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.

Rescoped 2026-11-30 (owner: review the stories and rescope where appropriate; umbrella Sprint 764). (1) Starts after umbrella Sprint 763 S1 and S2 are accepted. The K2 checks are the RLVR reward; while `bashy --bashsharp --check` passes scripts with type errors, the reward would pay for them. (2) The converter writes the typed signature K2 requires (typed inputs, typed result, @require, @ensure, @guard), and the held-out pass rate counts it. (3) The report gives the pass rate separately for skills that had a parity check and skills that had none (prose-only). Whether pairs with no parity check are used as training data is an owner decision when this starts.

Descoped 2026-11-30 by the owner. Conversion uses the open teacher only, premium-model output is never training data, and the open teacher's conversions are not a sound training set today; so converting public skills to build a training set is dropped. The sprint now uses the public skills to find and fill gaps in bashy's existing skill support (K6). Refile if a trusted conversion route exists.
