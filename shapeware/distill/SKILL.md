---
name: nanopipe-distill
description: Lifted stage 11 consolidation surface of nanopipe.
compatibility: bashy, Python 3.11 and the pinned nanochat source; CPU tiny profile.
metadata:
  type: shapeware
  shapeware: "0.1"
  implementation: nanopipe
  reference-commit: 6b2405b2a6b9bf1bf130dd8091427a24e4c44ae0
---
# Distill

Type: shapeware (lifted repository surface).

Stage 11 compares a weight merge and sequence-level distillation, records their held-out losses, and saves the winner. [CONTRACT.md](CONTRACT.md) defines observable behavior; [features.yaml](features.yaml) lists acceptance, and [dag.md](dag.md) is the lifecycle. Build changes the implementation in a work copy of nanopipe, never this folder.

## Run

From this folder, run `bashy dag -f dag.md source|build|test|install|run`. The implementation comes from the containing repository or a clone at the certified commit recorded in `.shapeware/impl`; subsequent steps use `${IMPL:-$(cat .shapeware/impl)}`. The reference uses `./nanopipe run distill --profile tiny` after `./nanopipe fixture --profile tiny`.

## Venue

Smoke profile on the GPU host (`docs/report-phase1.md`, one clean run of the whole chain, 14.5 minutes): stage 11 distill took **6.4 s** on gpu (merge beat sequence distillation on held-out loss). These are smoke-scale observations, not a quality result; the contract itself is certified on the tiny CPU profile only.

## Open questions for owner review

- Should the contract require the distill checkpoint metadata schema beyond file presence?
- Should a later drill establish a measured lifecycle band?
