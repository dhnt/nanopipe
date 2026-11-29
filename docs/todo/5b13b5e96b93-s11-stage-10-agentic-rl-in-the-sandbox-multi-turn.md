---
id: 5b13b5e96b93
kind: feature
title: 'S11: Stage 10: agentic RL in the sandbox (multi-turn)'
seq: 14
status: todo
priority: p2
labels:
    - nanopipe
created: 2026-11-29T04:21:45.575404Z
sprint: 750
sprint_id: f4ffc26c-98a7-5e48-b7dc-5f8e06198782
sprint_title: 'nanopipe: small frontier-shaped LLM pipeline in Bash#'
---

Phase 1. Depends on: S10, S8, S6.
Scope: a multi-turn environment: the model issues shell / Bash# / bashy todo and sprint commands, each run in a network-less container sandbox with a throwaway HOME; episode reward = outcome check (tests or store-state assertions), plus the stage-07 reward model for open-ended tasks. Curriculum from one-step to multi-step tasks. Rollouts bounded in turns and tokens.
Acceptance: smoke profile runs; sandbox task pass-rate delta vs the stage-09 checkpoint recorded; no network or host access from the sandbox.
Build against the shared interface contract (docs/plan.md section 5a): develop and test with `nanopipe fixture --profile tiny` on CPU; do not wait for earlier stages to be finished; the conductor integrates in S13. Deliver a tiny-profile test for this stage.

Common rules:
- Plan: docs/plan.md. Start from current origin/main; rebase before submitting.
- Commit trailers: Sprint: #750, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>.
- Fenced third-party code keeps an origin header (repository, commit, licence); update NOTICE / THIRD_PARTY.md in the same commit. Permissive licences only (MIT, BSD, Apache-2.0).
- No long training or heavy runs on a laptop or dev machine. GPU work only on the claimed GPU host, and only after H1 is accepted. Fast unit checks per story; long runs only in S13 and SH1.
- Public repo: no host names, addresses, home paths, personal names or credentials in code, docs or logs.
- bashy shapeware / software-shaping issues: if a bug or missing feature in bashy (dag, Bash#, conform, shapeware runbooks, sprint/todo, oci sandbox) BLOCKS this story, or a missing feature would CLEARLY SPEED IT UP, stop and tell the conductor (exact command, venue, expected vs actual, what it blocks or how much time it would save) and wait for the owner's decision. Minor issues: note them on this story and continue. Do not work around a bashy defect inside this repo without a recorded decision.
