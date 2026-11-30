---
id: 182c4c6ba3c0
kind: refactor
title: 'SH1e: Stage adapters in Bash# (sandbox, teacher, judge, container calls)'
seq: 27
status: done
priority: p2
labels:
    - nanopipe
    - shapeware
created: 2026-11-29T15:25:12.77032Z
assignee: codex-gpt6-astra
sprint: 750
sprint_id: f4ffc26c-98a7-5e48-b7dc-5f8e06198782
sprint_title: 'nanopipe: small frontier-shaped LLM pipeline in Bash#'
closed: 2026-11-29T19:47:54.119028Z
closed_by: claude-opus5.5
---

Runs AFTER SH1a and SH1b are accepted. Owner rule (2026-11-29): glue, bridges and adapters are written in Bash#; Python or other languages only wrapped inside Bash# fences.
Scope: the adapters inside stages, which are Python today:
- the sandbox runners (src/nanopipe/trajectories/sandbox.py, src/nanopipe/agent_rl/sandbox.py: `bashy oci` / podman calls, network-less containers, named volumes on Windows, kill on timeout);
- the RLVR reward sandbox (container invocation in src/nanopipe/stages/rlvr.py);
- the eval code judges' sandbox and the todo/sprint store runner (src/nanopipe/eval/judges.py);
- the teacher and judge HTTP clients (OpenAI-compatible endpoint: trajectories teacher, rm local judge).
Move each into a small Bash# adapter under adapters/ (one per concern: sandbox, teacher, judge) with a stable argv/JSON interface; the Python stage code calls the adapter (or the adapter wraps the Python) so every external process or service is reached through Bash#. Keep behaviour identical: the same safety flags (no network, read-only root, dropped capabilities, pids/memory limits), the same timeouts, Windows and POSIX both.
Acceptance: no subprocess call to podman/bashy oci and no HTTP client code remains in Python outside tests; all stage surfaces still pass cert + mutate (BASHY_HINTS=off); the tiny chain and tests pass; the GPU-host smoke run is re-run by the conductor afterwards.
