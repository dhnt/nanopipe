---
id: d713fae45b83
kind: task
title: 'S1: Repo skeleton: dag.md, stage stubs, CLI, profiles, nanochat pin'
seq: 4
status: done
priority: p1
labels:
    - nanopipe
created: 2026-11-29T04:21:39.863049Z
assignee: codex-gpt6-sol
sprint: 750
sprint_id: f4ffc26c-98a7-5e48-b7dc-5f8e06198782
sprint_title: 'nanopipe: small frontier-shaped LLM pipeline in Bash#'
closed: 2026-11-29T05:13:14.602001Z
closed_by: claude-opus5.5
---

Phase 1. Depends on: none (R0 runs in parallel and finalizes NOTICE/THIRD_PARTY; nanochat is MIT and cleared).
Scope: the layout in docs/plan.md section 5 AND the shared interface contract in section 5a (home layout, metrics.json keys, stages.yaml, profiles incl. tiny, `nanopipe fixture`, CLI, device rules, tests). S2-S12 are built in parallel against that contract, so it must be complete and tested in this story. dag.md with one target per stage (eval, data, tokenizer, pretrain, midtrain, longctx, sft, rm, dpo, rlvr, agent-rl, distill, release) chained by Requires:/Generates:, each with Effects:. stages/NN-<name>.bsh stubs (Bash#, ~~~py fences). A small CLI `nanopipe` with `stages [--json]` and `status [--json]` (others stubbed: run, eval, chat, serve, stop; errors to stderr, exit 2). profiles/smoke, pass1, target (depth, tokens, steps, seed). nanochat master pinned at 92d63d4e as a uv git dependency. Leave room for shapeware/ (phase 2) but do not create specs yet.
Acceptance: `nanopipe fixture --profile tiny` writes every stage input; each stub stage run with --profile tiny refuses without its input (exit 2) and succeeds against the fixture writing metrics.json + DONE; `pytest -m "not slow"` passes on CPU; `bashy dag --list` shows the 13 targets in order; `nanopipe stages --json` lists them; every stage file passes `bashy --bashsharp --check`; `uv sync` works; README updated.

Common rules:
- Plan: docs/plan.md. Start from current origin/main; rebase before submitting.
- Commit trailers: Sprint: #750, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>.
- Fenced third-party code keeps an origin header (repository, commit, licence); update NOTICE / THIRD_PARTY.md in the same commit. Permissive licences only (MIT, BSD, Apache-2.0).
- No long training or heavy runs on a laptop or dev machine. GPU work only on the claimed GPU host, and only after H1 is accepted. Fast unit checks per story; long runs only in S13 and SH1.
- Public repo: no host names, addresses, home paths, personal names or credentials in code, docs or logs.
- bashy shapeware / software-shaping issues: if a bug or missing feature in bashy (dag, Bash#, conform, shapeware runbooks, sprint/todo, oci sandbox) BLOCKS this story, or a missing feature would CLEARLY SPEED IT UP, stop and tell the conductor (exact command, venue, expected vs actual, what it blocks or how much time it would save) and wait for the owner's decision. Minor issues: note them on this story and continue. Do not work around a bashy defect inside this repo without a recorded decision.
