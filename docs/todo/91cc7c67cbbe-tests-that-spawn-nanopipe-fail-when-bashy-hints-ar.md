---
id: 91cc7c67cbbe
kind: bug
title: 'Tests that spawn nanopipe fail when bashy hints are on (hint JSON lines precede nanopipe: on stderr)'
seq: 52
status: todo
priority: p2
labels:
    - test
created: 2026-11-30T19:00:23.836406Z
---

Found 2026-11-30 while integrating S758 P2. tests/test_sft_jepa.py::test_refused_settings (4 cases) assert stderr.startswith('nanopipe:'). With BASHY_HINTS unset, the bashy interpreter running ./nanopipe writes hint JSON lines (cd, mkdir, mv) to stderr first. Reproduced on main 54395c8 (4 failed) and on P2 (4 failed); with BASHY_HINTS=off both pass. Class: test defect (venue-sensitive). Fix: the test helpers that spawn nanopipe set BASHY_HINTS=off in the child env (or conftest sets it), and/or the nanopipe launcher exports BASHY_HINTS=off for its own child bashy calls. Not P2's regression.
