---
id: c58f2997619f
kind: bug
title: 'pass1.bsh plan: restore/work lines print a stray trailing value'
seq: 67
status: todo
priority: p3
labels:
    - nanopipe
created: 2026-12-01T03:26:41.936503Z
---

In the pass1.bsh --dry-run plan, the follow-up 'restore' line ends with the run id glued onto the closing parenthesis, and the 'work' line ends with the job path glued the same way. Cosmetic: the launch itself is correct. Seen 2026-11-30 while preparing the J3+D3 session.
