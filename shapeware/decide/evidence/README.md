# decide: certification evidence

Reference source: `0ca78299d9a9230e153c9b0fc6fd2d1e9fbc9184` (D2b: `nanopipe decide --json`, on top
of D2a's stage 06b-decide). Date: 2026-11-30. Venue: macOS arm64, Python 3.11.14, PyTorch 2.9.1,
bashy with Bash# and conform. Tiny profile, CPU only, no downloads.
The sealed cert records the launcher digest; SKILL.md binds the source revision.

- Spec check: clean.
- Conform run (`bashy dag -f dag.md test`): 7/7 assertions PASS, 25 seconds.
- Cert: PASS; 7/7 assertions, three reference runs; zero noisy assertions; 92 seconds. See `cert.json`.
- Mutation: 64/64 killed, zero survivors. See `mutate.json`.
- Unit tests: `tests/test_decide_cli.py` (15 cases: the three answer types and a full-form choice,
  agreement with `load_decider`, `--run`, the text form, eight invalid questions, no run).
- Fast suite (`python -m pytest -q -m "not slow"`): 234 passed, 2 skipped.
- Canonical gate (`shapeware/index.bsh run` source, build, test): decide PASS on all three; the other
  surfaces match the pre-existing baseline exactly (data, pretrain, tokenizer, ui fail; todo 33e4318a).

## Replay from this surface directory

A prepared CPU environment and pinned nanochat source are prerequisites. The
source target records the implementation root; IMPL can select a work copy.

```sh
bashy dag -f dag.md source
impl=${IMPL:-$(cat .shapeware/impl)}
export IMPL="$impl" PYTHONPATH="$impl/src"
export PATH="$PWD:$impl/.venv/bin:$impl:$PATH"
bashy conform spec check .
bashy conform cert --contract CONTRACT.md --reference-cmd "$impl/nanopipe" --candidate-cmd "$impl/nanopipe" --bin nanopipe --runs 3 --dir "$PWD" --timeout 120s --out .shapeware/cert.json
bashy conform mutate CONTRACT.md --dir "$PWD" --timeout 120s --json
```

Every assertion creates fresh temporary state; no external reset is needed.
Built-in conform mutants perturb the probe's observed structural JSON or exit
status, not model quality or training source code. The adapter invokes the real
launcher through PATH, and certification explicitly substitutes `nanopipe`, not
the observer.
