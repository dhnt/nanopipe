# PT1 verification evidence

Base revision: `c7660072a5f50183f3b3c99a46ca89c207c070db`.
The source files tested by this delivery are bound by `source-sha256.json`.
Venue: CPU, macOS arm64, Python 3.11, PyTorch 2.9.1, bashy 345f01d.
All gates use `BASHY_HINTS=off`.

Final source verification:

- `pytest -q -m 'not slow'`: **170 passed, 2 skipped, 1 deselected** (559.55 s).
- Focused pretrain/midtrain/longctx and streaming/recovery tests: **16 passed** (12.87 s).
- `conform spec check` across all **16** shapeware contract folders: PASS.
- `git diff --check`: PASS.

The final non-slow test gate ran after the last implementation and test edit.
The skips are optional store-task checks; the deselected test requires an OCI
sandbox. No CUDA or paid pass1 run was performed.

| Surface | Certification (`--runs 3`) | Mutation |
| --- | --- | --- |
| pretrain | INCONCLUSIVE: F-03 fails on both base and candidate; other four assertions PASS | Refuses the failing baseline |
| midtrain | PASS, all 3 assertions, no noisy assertions | 22/22 killed |
| longctx | PASS, all 3 assertions, no noisy assertions | 22/22 killed |

The sealed certificate JSON files and mutation results are copied without
alteration. `baseline-cert.json` was produced from an untouched archive of the
base revision with its own state directory. No existing assertion was changed.
The required F-03 changes and their rationale are in
[training-stream.md](../../training-stream.md).

Certification compares the same launcher as reference and candidate; it checks
observable contract structure, not independent implementation equivalence.
The built-in mutation gate perturbs observed JSON/exit status. New Python
regressions additionally check real training data traversal and exact recovery.

## Replay

From a prepared repository root with the pinned nanochat source and dependencies:

```sh
export BASHY_HINTS=off OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export IMPL="$PWD" PYTHONPATH="$PWD/src" BASHPP_PYTHON="$PWD/.venv/bin/python"
export PATH="$PWD/.venv/bin:$PWD:$PATH"
.venv/bin/python -m pytest -q -m 'not slow'
.venv/bin/python -m pytest -q tests/test_training_stream.py tests/test_pretrain.py tests/test_midtrain.py tests/test_longctx.py
for d in shapeware/*/; do bashy conform spec check "$d" || exit 1; done
```

For each of `midtrain` and `longctx`, with `stage` set to that name:

```sh
export PATH="$PWD/shapeware/$stage:$PATH"
bashy conform cert --contract "shapeware/$stage/CONTRACT.md" \
  --reference-cmd "$PWD/nanopipe" --candidate-cmd "$PWD/nanopipe" \
  --bin nanopipe --runs 3 --dir "$PWD/shapeware/$stage" --timeout 120s \
  --out "docs/evidence/pt1/$stage-cert.json"
bashy conform mutate "shapeware/$stage/CONTRACT.md" \
  --dir "$PWD/shapeware/$stage" --timeout 120s --json
```

Pretrain uses the same certification arguments with `--fresh-home`; its mutation
command also supplies `--path "$PWD"`. Both deliberately retain the existing
F-03 assertion, so the reported blocker remains reproducible.
