---
id: 69e6ce414740
kind: task
title: 'P1: Full pass-1 run on AWS (shared checkpoint for J3 and D3)'
seq: 47
status: done
priority: p0
labels:
    - nanopipe
    - cloud
created: 2026-11-30T10:38:08.950628Z
assignee: claude-opus5.5
sprint: 758
sprint_id: dc94e64d-1887-5ef9-a67b-c72e2d85cdc1
sprint_title: 'nanopipe: LLM-JEPA as a swappable SFT implementation'
closed: 2026-12-01T03:26:16.722006Z
closed_by: claude-opus5.5
---

Run the full pass-1 profile end to end through tools/cloud/pass1.bsh. Use the caps from docs/report-cloud-validation.md: PASS1_CAP_PRETRAIN_S=34200, about 2x caps on the later stages, PASS1_WALL_CAP_S=61200. Owner-approved spend cap: USD 33 (ruling 2026-11-30); stop at the cap and report, never extend without a new approval. Outputs kept in the private prefix: the midtrain, longctx and SFT checkpoints, trajectories at pass-1 size, metrics, and timings per stage (these size the J3/D3 spend request). Evidence: run id, commit, cost; a short addendum to docs/report-cloud-validation.md. Runs alongside the Phase 1 coding; nothing in it depends on Sprint 758/759 code. Depends on: nothing.
Spec: docs/plan-jepa.md (Shared prerequisite) and docs/report-cloud-validation.md. Venue: AWS g6e via the S750 route; retry zones on capacity shortage. Common rules: start from origin/main; commit trailers Sprint: #758, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.
