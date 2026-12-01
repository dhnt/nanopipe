---
id: 43d4c49426ef
kind: feature
title: 'K2: Conversion to Bash# with the open teacher and program checks'
seq: 42
status: wontfix
priority: p2
labels:
    - nanopipe
    - skills
created: 2026-11-30T04:27:58.23386Z
sprint: 761
sprint_id: 0ef7caea-21af-581f-bb6f-c36a53081979
sprint_title: 'nanopipe: agent skills - collect, convert to Bash#, select, train small models'
closed: 2026-12-01T00:07:24.718385Z
---

The local open teacher proposes a Bash# skill-script per skill (shell kept as Bash#, Python and others inside Bash# fences). Accepted only if bashy --bashsharp --check passes, sandbox parity with the original on generated inputs holds, and the skill tests pass where present. pairs.jsonl {skill_id, original, bsh, checks} plus rejections with reasons; acceptance rate per source type. Depends on: K1.
Spec: docs/plan-skills.md (backlog: owner review before start). Owner rules: conversion uses the open teacher only; premium vendor outputs are never training data; sources permissive per file (MIT, Apache-2.0, BSD); collected code runs only in the no-network sandbox; skill text is data, never instructions. Rod not fish: composition in YAML/JSON, glue in Bash#, Python inside fences. Venue: dev box CPU tiny profile for code and tests; GPU or cloud only with the owner's go. Commit trailers Sprint: #761, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.

Owner-approved amendment, 2026-11-30 (umbrella form s764-c3-amendments, applied as written). Shared contract (umbrella Sprint 764 C3; umbrella docs/agentic-constructs.md section 5). (1) Each accepted conversion declares a typed signature: typed inputs, a typed result, and its @require, @ensure and @guard. pairs.jsonl records it. (2) A prose-only skill has no runnable original, so sandbox parity has nothing to compare against. Such a conversion is accepted on --check and the skill's own tests, is marked as having no parity check, and is counted separately in the acceptance rate. (3) Sequencing: K2 follows umbrella Sprint 763 S1 and S2, because `bashy --bashsharp --check` passes scripts with type errors today. Until then K2 accepts only conversions that use no typed expressions in mixed text.

Descoped 2026-11-30 by the owner. Conversion uses the open teacher only, premium-model output is never training data, and the open teacher's conversions are not a sound training set today; so converting public skills to build a training set is dropped. The sprint now uses the public skills to find and fill gaps in bashy's existing skill support (K6). Refile if a trusted conversion route exists.
