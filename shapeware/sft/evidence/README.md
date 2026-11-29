# sft: certification evidence

Reference source: `6b2405b2a6b9bf1bf130dd8091427a24e4c44ae0` (origin/main at start).
Date: 2026-11-29. Venue: macOS arm64, Python 3.11.14, PyTorch 2.9.1,
bashy build 345f01d, conform 0.1.1. Tiny profile, CPU only, no downloads.
The sealed cert records the launcher digest; SKILL.md binds the source revision.

- Spec check: clean.
- Cert: PASS; 3/3 assertions, three reference runs; zero noisy assertions. See `cert.json`.
- Mutation: 22/22 killed, zero survivors; 143.2 seconds. See `mutate.json`.
- Existing tests: 18 passed, 1 skipped (optional OCI image test); 89.74 seconds.
  Command: `python -m pytest tests/test_midtrain.py tests/test_longctx.py tests/test_trajectories.py tests/test_sft.py tests/test_chain.py -q`.
- Source/install lifecycle targets passed in the containing checkout. The shared
  lifecycle test route was also exercised on midtrain, all three assertions PASS.
- No stage implementation changed. A blind rebuild, standalone source acquisition,
  offline environment installation and GPU smoke were not measured in this lift.

## SH1a optional trajectories

The added F-04 assertion certifies the chat rung's general-mix fallback. The
sealed `sh1a-cert.json` reports PASS for F-01 through F-04 over three reference
runs with no noisy assertions. `sh1a-mutate.json` records 29/29 mutants killed.
The original F-03 metric key set remains unchanged.

## Replay from this surface directory

A prepared CPU environment and pinned nanochat source are prerequisites. The
source target records the implementation root; IMPL can select a work copy.

```sh
bashy dag -f dag.md source
impl=${IMPL:-$(cat .shapeware/impl)}
export IMPL="$impl" PYTHONPATH="$impl/src"
export PATH="$PWD:$impl/.venv/bin:$impl:$PATH"
bashy conform spec check .
bashy conform cert --contract CONTRACT.md --reference-cmd "$impl/nanopipe" --candidate-cmd "$impl/nanopipe" --bin nanopipe --runs 3 --dir "$PWD" --timeout 90s --out .shapeware/cert.json
bashy conform mutate CONTRACT.md --dir "$PWD" --timeout 90s --json
```

Every assertion creates fresh temporary state; no external reset is needed.
Mutation runs were bounded by an outer 840-second deadline. Built-in conform
mutants perturb the probe's observed structural JSON or exit status, not model
quality or training source code. The adapter invokes the real launcher through
PATH, and certification explicitly substitutes `nanopipe`, not the observer.

## Tooling findings

`bashy kb show shapeware-lift-app` and `bashy kb show shapeware-spec-from-app`
returned not-found in the repository and host rings of the installed build.
Both shipped runbooks were read directly from the cached bashy-update source.
This lookup/distribution mismatch was reported to the conductor; it did not
block certification and no repository workaround was added.
