---
id: 0c7475897734
kind: feature
title: 'I3: streaming ingest to versioned shards'
seq: 61
status: done
priority: p1
created: 2026-11-30T21:14:43.61239Z
assignee: codex-gpt6-astra
sprint: 765
sprint_id: 78e8dce9-c0c5-54a6-87c6-70e87e74062f
sprint_title: 'nanopipe: self-contained incremental training (offline bundle, streaming ingest, promote/rollback)'
closed: 2026-12-19T03:41:51.118176Z
closed_by: codex-gpt6-astra
submitted_by: codex-gpt6-astra
submitted: 2026-12-19T03:41:50.565807Z
---

nanopipe ingest reads an inbox folder; MinHash dedup against all earlier shards and the eval suites; licence and PII filters with logged reasons; append-only shards under numbered manifest generations; provenance per row; idempotent on rerun. Plan: docs/plan-incremental.md (story I3). Depends on: none. Venue: dev box CPU tiny tests; full canonical gate if a shared layer changes.
