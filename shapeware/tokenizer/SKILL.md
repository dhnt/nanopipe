---
metadata:
  implementation: .
  candidate-files: stages/02-tokenizer.bsh src/nanopipe/stages/tokenizer.py tests/test_data.py
---
# Tokenizer stage (02) surface

Stage 02 trains a nanochat rustbpe tokenizer on a sample of the
published data mix and measures held-out UTF-8 bytes per token. It
refuses with exit 2 when the data manifest is missing, which enforces
the stage order data-before-tokenizer. The lifted surface covers the
tiny CPU profile only. The stage unit tests live in
`tests/test_data.py` together with the data stage tests.

## Running the surface

Work from the repository root. No environment setup is needed: every
contract step pins its own absolute state directory
(`NANOPIPE_HOME="$PWD/.nanopipe"` under the spec folder), and F-01
wipes it first, so each run starts clean with or without `--reset-cmd`.

```sh
export PATH="$PWD:$PATH"
cd shapeware/tokenizer
bashy conform spec check .
bashy conform run CONTRACT.md --dir . --path "$PWD/../.." --timeout 120s
bashy conform cert --contract CONTRACT.md \
  --reference-cmd "$PWD/../../nanopipe" --candidate-cmd "$PWD/../../nanopipe" \
  --bin nanopipe --runs 3 --fresh-home --dir "$PWD" --out evidence/cert.json
bashy conform mutate CONTRACT.md --dir . --path "$PWD/../.." --timeout 120s \
  --json > evidence/mutate.json
bashy --bashsharp contract.bsh --check
```

`--dir .` keeps the `examples/` helper resolvable; all stage state
lives under `.nanopipe/` in the spec folder (gitignored).

## Contract map

- `F-01`: wipe `.nanopipe`, fixture, wipe `runs/`, then `run data` and `run tokenizer`
  with exit 0.
- `F-02`: `metrics.json` key set via `examples/metrics.py`; values open.
- `F-03`: `status --json` shows data and tokenizer done and later
  stages pending.
- `F-04`: tokenizer file, metrics, and `DONE` exist.
- `F-05`: `run tokenizer` without the data manifest exits 2.

## Venue

Smoke profile on the GPU host (`docs/report-phase1.md`, one clean run of the whole chain, 14.5 minutes): stage 02 tokenizer took **0.8 s** on cpu (32,768-entry BPE, 4.53 bytes/token on held-out text). These are smoke-scale observations, not a quality result; the contract itself is certified on the tiny CPU profile only.

## Known issues

- KI-1 [closed 2026-11-29]
  summary: the smoke run has run (`docs/report-phase1.md`); its per-stage
    wall time is in the Venue section. The contract still pins tiny-profile
    structure only, by design.
- KI-2 [closed 2026-11-29]
  summary: the runbooks ship with bashy (`bashy kb show shapeware-lift-app`);
    they were not reachable from the repo checkout when the folder was
    written (the repo's own kb has no such page), so the layout followed the
    story text and the conform sources. The layout was accepted at owner
    review gate 1.
- KI-3 [open, note]
  summary: cert still uses the same binary as reference and candidate
    because there is a single implementation; cross-implementation grading
    waits for a second implementation.

## Open questions

1. Does the owner accept `contract.bsh` as the effect-cap form, or is a
   different cap file wanted?
2. Should later surfaces share one `examples/metrics.py` helper instead
   of one copy per surface?
3. Is the closed-object reading right: any new `metrics.json` key must
   fail this contract until the spec is updated?
4. `nanopipe run` executes the stage file with the repository root as
   its working directory, while `fixture` and `status` run in the
   caller's directory (seen while debugging the cert failure: a
   relative `NANOPIPE_HOME` resolved to two different places). The
   contract pins an absolute `$PWD/.nanopipe` to work around this. Is
   that cwd split intended, or should the entry point normalize it?
5. Sealed evidence lives at `evidence/cert.json` and
   `evidence/mutate.json` per surface. Is that the layout the owner
   wants, or should it match the sft surface exactly?

## Decisions
- spec v2, owner approved 2026-11-29: F-03, F-05 revised for stage selection (effective chain in status, trajectories listed, eval not in the default rung; KI fixes). Review: docs/sh1f-assertion-review.md.
