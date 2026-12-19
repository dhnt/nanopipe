---
id: f5e9951d2ee2
kind: feature
title: 'I5: promotion gate, versions, rollback'
seq: 63
status: done
priority: p1
created: 2026-11-30T21:14:44.216494Z
assignee: codex-gpt6-astra
sprint: 765
sprint_id: 78e8dce9-c0c5-54a6-87c6-70e87e74062f
sprint_title: 'nanopipe: self-contained incremental training (offline bundle, streaming ingest, promote/rollback)'
closed: 2026-12-19T03:44:58.11395Z
closed_by: codex-gpt6-astra
submitted_by: codex-gpt6-astra
submitted: 2026-12-19T03:44:57.572163Z
---

Champion vs candidate on fixed held-out suites plus a recent slice; no-regression thresholds in the profile; nanopipe promote|rollback|versions (--json); keeps the last N versions; a rejected candidate is recorded with its gate result. Plan: docs/plan-incremental.md (story I5). Depends on: I4. Venue: dev box CPU tiny tests; full canonical gate if a shared layer changes.
