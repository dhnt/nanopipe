---
id: 99007cbed53f
kind: feature
title: 'S8: Stage 07: reward model (Bradley-Terry, AI feedback + verifier pairs)'
seq: 11
status: todo
priority: p2
labels:
    - nanopipe
created: 2026-11-29T04:21:43.871451Z
sprint: 750
sprint_id: f4ffc26c-98a7-5e48-b7dc-5f8e06198782
sprint_title: 'nanopipe: small frontier-shaped LLM pipeline in Bash#'
---

Phase 1. Depends on: S7, S6.
Scope: a reward head on the SFT backbone, Bradley-Terry loss (TRL RewardTrainer loss as a fence, Apache-2.0). Pairs: (a) verifier-ranked (pass beats fail) from S6; (b) AI-feedback pairs ranked by a local judge model using a short written constitution (committed). Held-out pair set.
Acceptance: held-out pairwise accuracy recorded (and above chance); reward-hacking probes (length, formatting, refusal-everything) recorded; the reward model is callable by stages 08-10; checkpoint written.
Build against the shared interface contract (docs/plan.md section 5a): develop and test with `nanopipe fixture --profile tiny` on CPU; do not wait for earlier stages to be finished; the conductor integrates in S13. Deliver a tiny-profile test for this stage.

Common rules:
- Plan: docs/plan.md. Start from current origin/main; rebase before submitting.
- Commit trailers: Sprint: #750, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>.
- Fenced third-party code keeps an origin header (repository, commit, licence); update NOTICE / THIRD_PARTY.md in the same commit. Permissive licences only (MIT, BSD, Apache-2.0).
- No long training or heavy runs on a laptop or dev machine. GPU work only on the claimed GPU host, and only after H1 is accepted. Fast unit checks per story; long runs only in S13 and SH1.
- Public repo: no host names, addresses, home paths, personal names or credentials in code, docs or logs.
- bashy shapeware / software-shaping issues: if a bug or missing feature in bashy (dag, Bash#, conform, shapeware runbooks, sprint/todo, oci sandbox) BLOCKS this story, or a missing feature would CLEARLY SPEED IT UP, stop and tell the conductor (exact command, venue, expected vs actual, what it blocks or how much time it would save) and wait for the owner's decision. Minor issues: note them on this story and continue. Do not work around a bashy defect inside this repo without a recorded decision.
