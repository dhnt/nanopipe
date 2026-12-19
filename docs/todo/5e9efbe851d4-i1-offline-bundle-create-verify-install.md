---
id: 5e9efbe851d4
kind: feature
title: 'I1: offline bundle create/verify/install'
seq: 59
status: done
priority: p1
created: 2026-11-30T21:14:43.006275Z
assignee: codex-gpt6-astra
sprint: 765
sprint_id: 78e8dce9-c0c5-54a6-87c6-70e87e74062f
sprint_title: 'nanopipe: self-contained incremental training (offline bundle, streaming ingest, promote/rollback)'
closed: 2026-12-19T03:41:36.143279Z
closed_by: codex-gpt6-astra
submitted_by: codex-gpt6-astra
submitted: 2026-12-19T03:41:35.619411Z
---

nanopipe bundle create|verify|install packs a wheel cache for uv.lock, the pinned nanochat source, model weights, the teacher GGUF and the eval image (podman save) with a checksum manifest; install + uv sync --offline work with no network; verify detects a changed file. Plan: docs/plan-incremental.md (story I1). Depends on: I0. Venue: dev box CPU tiny tests; full canonical gate if a shared layer changes.
