---
id: 9c029a5df7b1
kind: task
title: 'SH1: Phase 2: shaping round 1 per stage surface (parallel), then pass-1 run and report'
seq: 18
status: done
priority: p1
labels:
    - nanopipe
created: 2026-11-29T04:21:48.016598Z
assignee: claude-opus5.5
sprint: 750
sprint_id: f4ffc26c-98a7-5e48-b7dc-5f8e06198782
sprint_title: 'nanopipe: small frontier-shaped LLM pipeline in Bash#'
closed: 2026-11-30T07:12:24.642549Z
closed_by: claude-opus5.5
---

Phase 2. Depends on: L1.
Scope: the conductor files one child story per stage surface from the L1 findings (improvements, known issues, tbd features) and assigns them in parallel where surfaces do not share files (serial otherwise). Each change is made in a fresh work copy, graded by the installed surface (candidate check), and kept or dropped by the owner; existing assertions are never edited. Then run the pass1 profile (~150M) end to end on the GPU host and write docs/report-pass1.md.
Acceptance: at least one kept shaping change per stage surface (or a recorded reason why none); pass-1 completes with no TDR; report with a per-stage eval-delta table (CORE after 03-05; GSM8K, HumanEval and domain pass rates after 06-11; reward-model held-out accuracy; sandbox pass rate after 10); every non-pass classified by cause (spec gap, agent defect, judge defect, venue fault).

Common rules:
- Plan: docs/plan.md. Start from current origin/main; rebase before submitting.
- Commit trailers: Sprint: #750, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>.
- Fenced third-party code keeps an origin header (repository, commit, licence); update NOTICE / THIRD_PARTY.md in the same commit. Permissive licences only (MIT, BSD, Apache-2.0).
- No long training or heavy runs on a laptop or dev machine. GPU work only on the claimed GPU host, and only after H1 is accepted. Fast unit checks per story; long runs only in S13 and SH1.
- Public repo: no host names, addresses, home paths, personal names or credentials in code, docs or logs.
- bashy shapeware / software-shaping issues: if a bug or missing feature in bashy (dag, Bash#, conform, shapeware runbooks, sprint/todo, oci sandbox) BLOCKS this story, or a missing feature would CLEARLY SPEED IT UP, stop and tell the conductor (exact command, venue, expected vs actual, what it blocks or how much time it would save) and wait for the owner's decision. Minor issues: note them on this story and continue. Do not work around a bashy defect inside this repo without a recorded decision.
