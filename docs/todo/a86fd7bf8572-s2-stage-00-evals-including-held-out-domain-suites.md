---
id: a86fd7bf8572
kind: feature
title: 'S2: Stage 00: evals, including held-out domain suites'
seq: 5
status: todo
priority: p1
labels:
    - nanopipe
created: 2026-11-29T04:21:40.443075Z
sprint: 750
sprint_id: f4ffc26c-98a7-5e48-b7dc-5f8e06198782
sprint_title: 'nanopipe: small frontier-shaped LLM pipeline in Bash#'
---

Phase 1. Depends on: S1.
Scope: eval stage callable on any checkpoint (`nanopipe eval CKPT --json`). General: CORE, GSM8K, HumanEval/MBPP (nanochat fences). Domain, held out from all training data: (a) bash tasks with checkable outcomes; (b) Bash# tasks judged by `bashy --bashsharp --check` and by running the program; (c) todo/sprint tasks run against `bashy todo` / `bashy sprint` in a throwaway HOME, judged by the resulting store state. Each task set has a fixed train/held-out split and a manifest with hashes so stage 01 can decontaminate against it.
Acceptance: eval runs on a random-init smoke checkpoint and writes a metrics JSON with a fixed key set; domain sets have at least a small held-out split each; task runner works with no network.
Build against the shared interface contract (docs/plan.md section 5a): develop and test with `nanopipe fixture --profile tiny` on CPU; do not wait for earlier stages to be finished; the conductor integrates in S13. Deliver a tiny-profile test for this stage.

Common rules:
- Plan: docs/plan.md. Start from current origin/main; rebase before submitting.
- Commit trailers: Sprint: #750, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>.
- Fenced third-party code keeps an origin header (repository, commit, licence); update NOTICE / THIRD_PARTY.md in the same commit. Permissive licences only (MIT, BSD, Apache-2.0).
- No long training or heavy runs on a laptop or dev machine. GPU work only on the claimed GPU host, and only after H1 is accepted. Fast unit checks per story; long runs only in S13 and SH1.
- Public repo: no host names, addresses, home paths, personal names or credentials in code, docs or logs.
- bashy shapeware / software-shaping issues: if a bug or missing feature in bashy (dag, Bash#, conform, shapeware runbooks, sprint/todo, oci sandbox) BLOCKS this story, or a missing feature would CLEARLY SPEED IT UP, stop and tell the conductor (exact command, venue, expected vs actual, what it blocks or how much time it would save) and wait for the owner's decision. Minor issues: note them on this story and continue. Do not work around a bashy defect inside this repo without a recorded decision.
