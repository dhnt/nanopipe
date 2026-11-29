---
id: 5beef489763d
kind: test
title: 'S13: Phase-1 milestone: smoke profile end to end on the GPU host'
seq: 16
status: done
priority: p1
labels:
    - nanopipe
created: 2026-11-29T04:21:46.855316Z
assignee: claude-opus5.5
sprint: 750
sprint_id: f4ffc26c-98a7-5e48-b7dc-5f8e06198782
sprint_title: 'nanopipe: small frontier-shaped LLM pipeline in Bash#'
closed: 2026-11-29T14:12:15.412162Z
closed_by: claude-opus5.5
---

Phase 1. Depends on: S12, H1. Venue: the GPU host per H1 rules.
Scope: run all 13 stages with the smoke profile from a clean checkout: `bashy dag` from data to release.
Acceptance: every target exits 0 and writes its Generates: outputs; total under 1 hour; logs, metrics and versions kept; a per-stage table (time, peak memory, metric); a `phase1-source-complete` tag on main. Any failure classified by cause (code defect, venue fault, bashy issue).

Common rules:
- Plan: docs/plan.md. Start from current origin/main; rebase before submitting.
- Commit trailers: Sprint: #750, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>.
- Fenced third-party code keeps an origin header (repository, commit, licence); update NOTICE / THIRD_PARTY.md in the same commit. Permissive licences only (MIT, BSD, Apache-2.0).
- No long training or heavy runs on a laptop or dev machine. GPU work only on the claimed GPU host, and only after H1 is accepted. Fast unit checks per story; long runs only in S13 and SH1.
- Public repo: no host names, addresses, home paths, personal names or credentials in code, docs or logs.
- bashy shapeware / software-shaping issues: if a bug or missing feature in bashy (dag, Bash#, conform, shapeware runbooks, sprint/todo, oci sandbox) BLOCKS this story, or a missing feature would CLEARLY SPEED IT UP, stop and tell the conductor (exact command, venue, expected vs actual, what it blocks or how much time it would save) and wait for the owner's decision. Minor issues: note them on this story and continue. Do not work around a bashy defect inside this repo without a recorded decision.

## Owner decisions for S13 (2026-11-28, recorded by the conductor)

- **Sandbox:** start the existing `gate` podman machine on the GPU host, for S13 only. This is a start, not a reconfiguration. Containers run with no network and a throwaway HOME, and the machine is stopped after S13. `podman-machine-default` is never touched.
- **Teacher:** for the smoke profile, Qwen2.5-Coder-1.5B-Instruct (Apache-2.0, ~1 GB Q4 GGUF) served by llama.cpp's Windows CPU build (MIT) on the host CPU, so the GPU stays free for training. The 20–30B teachers remain for pass 1.
- **todo/sprint tasks:** disabled in the smoke run (evals and agentic RL), because of bashy issue 47152899: todo/sprint in a fresh HOME clones bashy and downloads Go. The Phase-1 report records this as a gap; the bashy fix is decided after Phase 1.
