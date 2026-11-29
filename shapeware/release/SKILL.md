---
name: nanopipe-release
description: Lifted stage 12 export and service surface of nanopipe.
compatibility: bashy, Python 3.11 and the pinned nanochat source; CPU tiny profile.
metadata:
  type: shapeware
  shapeware: "0.1"
  implementation: nanopipe
  reference-commit: 6b2405b2a6b9bf1bf130dd8091427a24e4c44ae0
---
# Release

Type: shapeware (lifted repository surface).

Stage 12 evaluates refusals and exports safetensors with a recorded GGUF gap. It also serves and stops a local chat endpoint. [CONTRACT.md](CONTRACT.md) defines observable behavior, [features.yaml](features.yaml) lists acceptance, and [dag.md](dag.md) is the lifecycle. Build changes the implementation in a work copy of nanopipe, never this folder.

## Run

From this folder, run `bashy dag -f dag.md source|build|test|install|run|serve|stop`. The implementation comes from the containing repository or a clone at the certified commit recorded in `.shapeware/impl`; subsequent steps use `${IMPL:-$(cat .shapeware/impl)}`. The reference uses `./nanopipe run release --profile tiny` after `./nanopipe fixture --profile tiny` and `./nanopipe run distill --profile tiny`.

## Venue

Smoke profile on the GPU host (`docs/report-phase1.md`, one clean run of the whole chain, 14.5 minutes): stage 12 release took **8.6 s** on gpu (refusal set 18/18, 63-tensor safetensors export). These are smoke-scale observations, not a quality result; the contract itself is certified on the tiny CPU profile only.

## Open questions for owner review

- Should a repeated `stop` become idempotent? The reference exits 2.
- What implementation or interoperability target should close the GGUF gap?
- Should a later drill establish a measured lifecycle band?
