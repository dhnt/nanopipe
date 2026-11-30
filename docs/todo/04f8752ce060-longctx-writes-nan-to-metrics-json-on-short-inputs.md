---
id: 04f8752ce060
kind: bug
title: longctx writes NaN to metrics.json on short inputs; jq rejects it and nanopipe status --json fails afterwards
seq: 53
status: todo
priority: p1
labels:
    - observability
created: 2026-11-30T19:54:55.569014Z
---

Found 2026-11-30 by the S758 P3 worker. On fixture inputs, longctx records "train_loss_mean": NaN (Python json.dumps default allow_nan) in metrics.json. JSON has no NaN: jq refuses the file, so nanopipe status --json (and the UI, and the cloud status) break once longctx has run. Cause to confirm: the mean of an empty loss list when no example reaches a phase's length. Fix where it lives: longctx records null (or omits the key) when no step ran, and core writes metrics with allow_nan=False so any non-finite value fails loudly in tests. Observability defect for real runs (owner ruling 2026-11-30).
