---
id: ebd957732bbd
kind: feature
title: 'I6: scheduled increments + console view'
seq: 64
status: assigned
priority: p2
created: 2026-11-30T21:14:44.512314Z
assignee: codex-gpt6-astra
sprint: 765
sprint_id: 78e8dce9-c0c5-54a6-87c6-70e87e74062f
sprint_title: 'nanopipe: self-contained incremental training (offline bundle, streaming ingest, promote/rollback)'
---

Periodic increment via bashy dag or cron using the existing control verbs; console (human-first) shows versions, increments, gate results, percent and ETA; every console action has a CLI path. Plan: docs/plan-incremental.md (story I6). Depends on: I5. Venue: dev box CPU tiny tests; full canonical gate if a shared layer changes.
