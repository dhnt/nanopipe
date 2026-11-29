---
metadata:
  implementation: .
  candidate-files: stages/03-pretrain.bsh src/nanopipe/stages/pretrain.py tests/test_pretrain.py
---
# Pretrain stage (03) surface

Stage 03 trains the pinned nanochat GPT through the stable WSD phase on
the tiny mix and tokenizer, and saves a checkpoint:
`runs/<profile>/03-pretrain/ckpt/model_000000.pt` plus
`meta_000000.json`. It refuses with exit 2 when the tokenizer file or
the data manifest is missing, which enforces the stage order
data-and-tokenizer-before-pretrain. The lifted surface covers the tiny
CPU profile only.

## Running the surface

Work from the repository root. No environment setup is needed: every
contract step pins its own absolute state directory
(`NANOPIPE_HOME="$PWD/.nanopipe"` under the spec folder), and F-01
wipes it first, so each run starts clean with or without `--reset-cmd`.

```sh
export PATH="$PWD:$PATH"
cd shapeware/pretrain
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

- `F-01`: wipe `.nanopipe`, fixture, wipe `runs/`, then `run data`, `run tokenizer`,
  and `run pretrain` with exit 0.
- `F-02`: `metrics.json` key set via `examples/metrics.py`; values open.
- `F-03`: `status --json` shows data, tokenizer, and pretrain done and
  later stages pending.
- `F-04`: checkpoint files, metrics, and `DONE` exist.
- `F-05`: `run pretrain` without the tokenizer file exits 2.

## Venue

Smoke profile on the GPU host (`docs/report-phase1.md`, one clean run of the whole chain, 14.5 minutes): stage 03 pretrain took **26.9 s** on gpu (100 steps, loss 10.40 to 5.98, 7.6k tokens/s). These are smoke-scale observations, not a quality result; the contract itself is certified on the tiny CPU profile only.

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
- spec v2, owner approved 2026-11-29: F-03 revised for stage selection (effective chain in status, trajectories listed, eval not in the default rung; KI fixes). Review: docs/sh1f-assertion-review.md.
