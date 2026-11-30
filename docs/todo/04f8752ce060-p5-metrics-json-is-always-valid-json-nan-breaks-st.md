---
id: 04f8752ce060
kind: bug
title: 'P5: metrics.json is always valid JSON (NaN breaks status, UI and cloud status)'
seq: 53
status: done
priority: p0
labels:
    - observability
created: 2026-11-30T19:54:55.569014Z
assignee: claude-opus5.5
sprint: 758
sprint_id: dc94e64d-1887-5ef9-a67b-c72e2d85cdc1
sprint_title: 'nanopipe: LLM-JEPA as a swappable SFT implementation'
closed: 2026-11-30T20:28:52.666966Z
closed_by: claude-opus5.5
---

Found 2026-11-30 by the S758 P3 worker. On fixture inputs, longctx records "train_loss_mean": NaN (Python json.dumps default allow_nan) in metrics.json. JSON has no NaN: jq refuses the file, so nanopipe status --json (and the UI, and the cloud status) break once longctx has run. Cause to confirm: the mean of an empty loss list when no example reaches a phase's length. Fix where it lives: longctx records null (or omits the key) when no step ran, and core writes metrics with allow_nan=False so any non-finite value fails loudly in tests. Observability defect for real runs (owner ruling 2026-11-30).
