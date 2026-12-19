---
id: e599b77ca0d8
kind: feature
title: 'I0: offline inventory and NANOPIPE_OFFLINE refusal'
seq: 58
status: done
priority: p0
created: 2026-11-30T21:14:42.700656Z
assignee: codex-gpt6-astra
sprint: 765
sprint_id: 78e8dce9-c0c5-54a6-87c6-70e87e74062f
sprint_title: 'nanopipe: self-contained incremental training (offline bundle, streaming ingest, promote/rollback)'
closed: 2026-12-19T03:39:25.820767Z
closed_by: codex-gpt6-astra
submitted_by: codex-gpt6-astra
submitted: 2026-12-19T03:39:25.279664Z
---

Every network touch (hf.fetch, nanopipe source, uv sync, eval image pull, teacher GGUF, any other found) listed with file:line, resource and local replacement in docs/offline.md; NANOPIPE_OFFLINE=1 makes each one exit 2 naming the resource; tests per touch. Plan: docs/plan-incremental.md (story I0). Depends on: none. Venue: dev box CPU tiny tests; full canonical gate if a shared layer changes.
