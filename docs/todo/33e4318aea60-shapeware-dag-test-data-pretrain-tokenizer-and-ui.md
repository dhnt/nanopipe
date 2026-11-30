---
id: 33e4318aea60
kind: bug
title: 'shapeware dag test: data, pretrain, tokenizer and ui surfaces fail their own test target'
seq: 48
status: todo
priority: p2
labels:
    - nanopipe
    - shapeware
created: 2026-11-30T11:12:07.099648Z
---

Pre-existing, found while gating Sprint 759 K4 (2026-11-30). Canonical gate: IMPL=<checkout> bashy --bashsharp shapeware/index.bsh run source|build|test. On clean origin/main aa97958: 12 surfaces pass; data, pretrain, tokenizer fail (exit 4) and ui fails (exit 1). Root cause (worker analysis, confirmed by reproduction on the clean baseline): data/pretrain/tokenizer dag.md test runs pytest tests/test_*.py from the surface folder, so the file is not found; ui contract calls ui-probe, which is not on PATH in the test target. Classification: test/harness defect in the surfaces' dag.md, not a product defect (the wrapped unit tests pass in the fast suite). Not repaired in 758/759; tracked here. Fix: run pytest from $IMPL and put the surface folder on PATH, without editing any assertion.
Also the source target: data, pretrain and tokenizer fail source with exit 127 (their dag.md runs ./nanopipe from the surface folder); seen on the clean baseline aa97958 (source rc=1) and again during D2a, same cause.

## 2026-11-30: ui surface fixed (S758 P3, d6c2a4a)
- **Root cause (venue):** the ui dag `test` target did not put `ui-probe` on PATH, so it exited with 127.
- **Fix:** the target adds the surface folder to PATH. UI-01 to UI-05 now pass.
- **Still open:** data, pretrain and tokenizer (source and test).
