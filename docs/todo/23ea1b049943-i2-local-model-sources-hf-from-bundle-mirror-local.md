---
id: 23ea1b049943
kind: feature
title: 'I2: local model sources (hf: from bundle/mirror, local:PATH)'
seq: 60
status: done
priority: p1
created: 2026-11-30T21:14:43.311019Z
assignee: codex-gpt6-astra
sprint: 765
sprint_id: 78e8dce9-c0c5-54a6-87c6-70e87e74062f
sprint_title: 'nanopipe: self-contained incremental training (offline bundle, streaming ingest, promote/rollback)'
closed: 2026-12-19T03:41:43.821426Z
closed_by: codex-gpt6-astra
submitted_by: codex-gpt6-astra
submitted: 2026-12-19T03:41:43.32058Z
---

hf: resolves from the bundle or a local mirror with its licence record kept; local:PATH is accepted where hf: is; under NANOPIPE_OFFLINE=1 the hub is never contacted (test with the fetch stubbed to fail). Plan: docs/plan-incremental.md (story I2). Depends on: I0. Venue: dev box CPU tiny tests; full canonical gate if a shared layer changes.
