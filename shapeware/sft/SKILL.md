---
name: nanopipe-sft
description: Fine-tune the long-context checkpoint on the tiny chat/tool-use fixtures with assistant-token supervision and domain evaluation.
metadata:
  type: shapeware
  implementation: https://github.com/dhnt/nanopipe
  reference-commit: 6b2405b2a6b9bf1bf130dd8091427a24e4c44ae0
  shapeware: "0.1"
---
# nanopipe sft

Type: shapeware (v0.1), lifted repository surface.

This folder specifies the **sft** surface of **dhnt/nanopipe**, reference
commit `6b2405b2a6b9bf1bf130dd8091427a24e4c44ae0`. Fine-tune the long-context checkpoint on the tiny chat/tool-use fixtures with assistant-token supervision and domain evaluation.
The behaviour is [CONTRACT.md](CONTRACT.md), with [features.yaml](features.yaml)
and runnable observation recipes under [examples/](examples/).
Gate evidence and replay commands are in [evidence/README.md](evidence/README.md).

## Run block

- **Use:** from this folder, `bashy dag -f dag.md source`, then `bashy dag -f dag.md run`.
- **Build:** change the implementation in a work copy of the repository, never
  this installed specification folder. Resolve the work copy with `IMPL` or
  `.shapeware/impl`; follow `dag.md` source/build/install steps.
- **Check:** `bashy dag -f dag.md test` runs this folder's contract against that
  work copy. Inspect assertion results, not only the process exit status.
- **Report:** provide reference/candidate revisions, assertion counts, noise,
  mutation counts, known issues and remaining owner questions. Do not promote
  a candidate solely because its launcher exits zero.

## Reference operation (not required of other implementations)

The five lifecycle steps in [dag.md](dag.md) are exact and non-interactive.
All are Band: unmeasured. No rebuild-band claim is made. The measurement adapter
`sft-probe` contains observation/setup logic only; it invokes nanopipe through
PATH so conform can substitute the candidate launcher. Each assertion makes an
isolated tiny fixture and removes it when done. The local test venue is macOS
arm64, Python 3.11.14, PyTorch 2.9.1, bashy with Bash# and conform, and pinned nanochat
`92d63d4e8bb4df75c3b71618f31ddde2378b2bcd`. A prepared CPU Python environment and
cached upstream source are prerequisites. Certification needs no network, GPU,
model service or large model download. `IMPL` identifies the implementation root.
The effect cap covers local reads, writes and execution. Source acquisition is
a separate lifecycle operation with declared net effect; it is not part of tests.

## Venue

Smoke profile on the GPU host (`docs/report-phase1.md`, one clean run of the whole chain, 14.5 minutes): stage 06 sft took **8.2 s** on gpu (train loss 8.96 to 8.04 on 12 examples). These are smoke-scale observations, not a quality result; the contract itself is certified on the tiny CPU profile only.

## Known issues

None observed in the certified tiny scope. Exact coverage and omissions are in
CONTRACT.md. GPU smoke results are outside this lift and were not awaited.

## Open questions

- Should future compatible metric keys be allowed, or should the exact key set remain versioned?
- A blind rebuild and standalone-folder drill have not been performed; what band should the owner measure?
- Should tiny SFT consume newly generated stage-05a trajectories instead of its checked-in fixture?
- Are preference-pair side files intended for SFT? The reference produces none.
