---
id: 4ffc2fefe147
kind: feature
title: 'S4: Stage 03: pretraining on ROCm (Muon, WSD schedule)'
seq: 7
status: todo
priority: p2
labels:
    - nanopipe
created: 2026-11-29T04:21:41.587359Z
sprint: 750
sprint_id: f4ffc26c-98a7-5e48-b7dc-5f8e06198782
sprint_title: 'nanopipe: small frontier-shaped LLM pipeline in Bash#'
---

Phase 1. Depends on: S3, H1 (accepted). Venue: GPU host per H1 rules.
Scope: nanochat base_train as a fence: dense model, Muon + AdamW, warmup-stable-decay schedule (so the decay phase becomes stage 04), ROCm settings from H1 (SDPA attention, no fp8, single process, gloo). Optional modded-nanogpt tricks only if they help at small scale (record the ablation). Checkpoints at the end of the stable phase.
Acceptance: smoke profile trains, writes a checkpoint and a metrics file, and S2 evals run on it; tokens/s and peak memory recorded; no TDR.
Build against the shared interface contract (docs/plan.md section 5a): develop and test with `nanopipe fixture --profile tiny` on CPU; do not wait for earlier stages to be finished; the conductor integrates in S13. Deliver a tiny-profile test for this stage.

Common rules:
- Plan: docs/plan.md. Start from current origin/main; rebase before submitting.
- Commit trailers: Sprint: #750, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>.
- Fenced third-party code keeps an origin header (repository, commit, licence); update NOTICE / THIRD_PARTY.md in the same commit. Permissive licences only (MIT, BSD, Apache-2.0).
- No long training or heavy runs on a laptop or dev machine. GPU work only on the claimed GPU host, and only after H1 is accepted. Fast unit checks per story; long runs only in S13 and SH1.
- Public repo: no host names, addresses, home paths, personal names or credentials in code, docs or logs.
- bashy shapeware / software-shaping issues: if a bug or missing feature in bashy (dag, Bash#, conform, shapeware runbooks, sprint/todo, oci sandbox) BLOCKS this story, or a missing feature would CLEARLY SPEED IT UP, stop and tell the conductor (exact command, venue, expected vs actual, what it blocks or how much time it would save) and wait for the owner's decision. Minor issues: note them on this story and continue. Do not work around a bashy defect inside this repo without a recorded decision.
