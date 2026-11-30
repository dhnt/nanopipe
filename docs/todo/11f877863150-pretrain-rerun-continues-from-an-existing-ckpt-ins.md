---
id: 11f877863150
kind: bug
title: pretrain rerun continues from an existing ckpt/ instead of starting fresh
seq: 54
status: todo
priority: p2
labels:
    - pipeline
created: 2026-11-30T19:54:55.802187Z
---

Found 2026-11-30 by the S758 P3 worker: rerunning stage 03 when ckpt/ exists (no .resume) starts from that checkpoint, so a 'fresh' rerun is not fresh. P-42 removes both .resume and ckpt/ before its run. Decide the intended semantics (fresh unless resume) and make status/notes state it.
