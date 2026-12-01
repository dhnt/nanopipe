---
id: f14883cb8578
kind: task
title: 'P10: the console follows a cloud run'
seq: 69
status: done
priority: p1
labels:
    - nanopipe
    - ui
    - cloud
created: 2026-12-01T04:09:29.676766Z
assignee: claude-opus5.5
sprint: 758
sprint_id: dc94e64d-1887-5ef9-a67b-c72e2d85cdc1
sprint_title: 'nanopipe: LLM-JEPA as a swappable SFT implementation'
closed: 2026-12-01T05:05:05.830374Z
closed_by: claude-opus5.5
---

Owner, 2026-11-30 20:15 PST: open the console to watch the J3+D3 cloud session, without wrong progress.
Gap: the console (nanopipe ui) reads only a local NANOPIPE_HOME, so a cloud run can be followed only through `pass1.bsh status`. In job mode, the arms' traces live in the job scratch, which is not synced.
Acceptance:
- The console takes a cloud run id. It shows the run's stages, or the job's steps, as circles. The active circle has its % and the run ETA from status.json (likely and latest, with the basis), and spend against the stop.
- It refreshes on the heartbeat; credentials stay out of the page.
- A job publishes its step list and its current step's progress in status.json.
- A stale or missing status file is shown as stale with its age, never as progress.
- Human-first rules apply (docs/ui.md design principle).
- Tests: a status.json fixture renders correctly, and a stale one is shown as stale.
