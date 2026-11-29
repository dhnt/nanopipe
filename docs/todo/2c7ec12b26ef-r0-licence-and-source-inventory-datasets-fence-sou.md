---
id: 2c7ec12b26ef
kind: doc
title: 'R0: Licence and source inventory: datasets, fence sources, teacher models'
seq: 1
status: done
priority: p1
labels:
    - nanopipe
created: 2026-11-29T04:21:38.104543Z
assignee: muse-conductor
sprint: 750
sprint_id: f4ffc26c-98a7-5e48-b7dc-5f8e06198782
sprint_title: 'nanopipe: small frontier-shaped LLM pipeline in Bash#'
closed: 2026-11-29T04:45:04.093117Z
closed_by: claude-opus5.5
---

Phase 0. Depends on: none.
Scope: complete the inventory seeded in NOTICE and docs/plan.md section 4. For every dataset (FineWeb-Edu class web data, code data, math data, instruction/SFT sets), every repository whose code will be fenced, and every teacher model: URL, exact commit or version, licence, allowed use (training, redistribution of derived shards), attribution needed.
Confirm which stages pochenai/nano-llm-posttraining actually covers (SFT, DPO, GRPO, reward model?). Record exclusions with reasons (speed_llama3: no licence; commercial model outputs whose terms forbid training other models).
Acceptance: THIRD_PARTY.md with the full table; NOTICE updated; an excluded list; every dataset and teacher the later stories need is either cleared or replaced; nothing downloaded or vendored in this story.

Common rules:
- Plan: docs/plan.md. Start from current origin/main; rebase before submitting.
- Commit trailers: Sprint: #750, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>.
- Fenced third-party code keeps an origin header (repository, commit, licence); update NOTICE / THIRD_PARTY.md in the same commit. Permissive licences only (MIT, BSD, Apache-2.0).
- No long training or heavy runs on a laptop or dev machine. GPU work only on the claimed GPU host, and only after H1 is accepted. Fast unit checks per story; long runs only in S13 and SH1.
- Public repo: no host names, addresses, home paths, personal names or credentials in code, docs or logs.
- bashy shapeware / software-shaping issues: if a bug or missing feature in bashy (dag, Bash#, conform, shapeware runbooks, sprint/todo, oci sandbox) BLOCKS this story, or a missing feature would CLEARLY SPEED IT UP, stop and tell the conductor (exact command, venue, expected vs actual, what it blocks or how much time it would save) and wait for the owner's decision. Minor issues: note them on this story and continue. Do not work around a bashy defect inside this repo without a recorded decision.
