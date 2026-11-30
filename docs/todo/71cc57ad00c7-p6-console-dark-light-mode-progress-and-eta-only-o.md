---
id: 71cc57ad00c7
kind: feature
title: 'P6: console dark/light mode; progress and ETA only on the active stage'
seq: 55
status: done
priority: p1
created: 2026-11-30T20:34:49.263567Z
assignee: claude-opus5.5
sprint: 758
sprint_id: dc94e64d-1887-5ef9-a67b-c72e2d85cdc1
sprint_title: 'nanopipe: LLM-JEPA as a swappable SFT implementation'
closed: 2026-11-30T20:42:10.018436Z
closed_by: claude-opus5.5
---

Owner 2026-11-30 after viewing the console: (a) dark/light mode; (b) the progress is only needed for the currently active stage. Acceptance: the page follows the system colour scheme by default, with an Auto/Light/Dark toggle that is remembered in the browser (a view preference, not a pipeline action, so no CLI path; the parity table says so). Circles show a progress bar only for the running or paused stage and an ETA only for the running one; pending estimates remain in the header finish and in a selected stage's details. Contrast stays readable in both themes. Existing UI assertions unchanged; tests cover both behaviours.
