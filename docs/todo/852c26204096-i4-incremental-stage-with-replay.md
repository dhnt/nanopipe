---
id: 852c26204096
kind: feature
title: 'I4: incremental stage with replay'
seq: 62
status: done
priority: p1
created: 2026-11-30T21:14:43.918109Z
assignee: codex-gpt6-astra
sprint: 765
sprint_id: 78e8dce9-c0c5-54a6-87c6-70e87e74062f
sprint_title: 'nanopipe: self-contained incremental training (offline bundle, streaming ingest, promote/rollback)'
closed: 2026-12-19T03:43:30.290489Z
closed_by: codex-gpt6-astra
submitted_by: codex-gpt6-astra
submitted: 2026-12-19T03:43:29.766732Z
---

Stage continues from the current champion on new generations plus a replay sample (INCR_REPLAY_RATIO); SFT, DPO when preference rows exist; resumable; records the generations each version saw; P2 progress/trace and P3 control apply. Plan: docs/plan-incremental.md (story I4). Depends on: I3. Venue: dev box CPU tiny tests; full canonical gate if a shared layer changes.
