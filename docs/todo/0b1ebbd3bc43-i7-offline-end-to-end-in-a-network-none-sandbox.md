---
id: 0b1ebbd3bc43
kind: feature
title: 'I7: offline end-to-end in a network=none sandbox'
seq: 65
status: done
priority: p1
created: 2026-11-30T21:14:44.814335Z
assignee: codex-gpt6-astra
sprint: 765
sprint_id: 78e8dce9-c0c5-54a6-87c6-70e87e74062f
sprint_title: 'nanopipe: self-contained incremental training (offline bundle, streaming ingest, promote/rollback)'
closed: 2026-12-19T03:53:13.718999Z
closed_by: codex-gpt6-astra
submitted_by: codex-gpt6-astra
submitted: 2026-12-19T03:53:13.203996Z
---

Sandbox with --network none on the gate host: bundle install, initial tiny training, three increments from a synthetic stream (one rejected by the gate), promote and rollback; finishes in minutes; raw evidence kept. Plan: docs/plan-incremental.md (story I7). Depends on: I1-I6. Venue: dev box CPU tiny tests; full canonical gate if a shared layer changes.
