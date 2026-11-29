---
name: nanopipe-rlvr
description: Update the DPO policy using verifiable rewards and publish its reward curve and domain pass-rate measurements.
metadata:
  type: shapeware
  implementation: https://github.com/dhnt/nanopipe.git
  reference-commit: "6b2405b2a6b9bf1bf130dd8091427a24e4c44ae0"
---

# nanopipe 09-rlvr

Type: shapeware (lifted surface)

This folder specifies the `rlvr` surface of nanopipe. The `source` target
locates the implementation in the containing repository or checks out the
reference commit recorded above when this folder stands alone.

Update the DPO policy using verifiable rewards and publish its reward curve and domain pass-rate measurements. The input is 08-dpo. [CONTRACT.md](CONTRACT.md) defines completion,
ordering and recorded metrics. [examples/layout.json](examples/layout.json)
shows the tiny output layout.

## Use, check and change the surface

Use the lifecycle from this folder. Compare the run directory with the
example layout. Check a change with the stage test target and the contract
certificate. To build a change, create a work copy of the implementation,
set IMPL to its absolute path and edit that copy. Report its revision,
assertion verdicts, mutation score and any open question for owner review.

## Operating the reference

Run targets from this folder with `bashy dag -f dag.md <target>`.
Start with `source`. Build and install in the implementation work copy.
Set IMPL to select an existing prepared checkout. The reference venue is
macOS or Linux, Python 3.11+, bashy, CPU torch and the pinned nanochat source.
The gates run offline using that prepared environment. The source target can
clone the repository at the recorded reference commit and prepare the pinned
nanochat checkout. For offline source resolution, point NANOPIPE_REPOSITORY
and NANOCHAT_REPOSITORY at local git mirrors. Install uses the uv wheel cache.
The alone target exercises these steps on a copy outside the repository.

With NANOPIPE_HOME pointing at prepared inputs, run
`./nanopipe run rlvr --profile tiny` from the implementation root.
For a fixture-backed demonstration use `bashy dag -f dag.md run`. For the
three-run certificate or mutation score use `cert` or `mutate`. Both create
a private fixture and start every trial from the same state. Gate reports
are written to .shapeware/evidence/. Set CANDIDATE to a prepared launcher
to certify a separate implementation.

## Venue

Smoke profile on the GPU host (`docs/report-phase1.md`, one clean run of the whole chain, 14.5 minutes): stage 09 rlvr took **184.6 s** on gpu + sandbox (1 update, then no prompt with a learning signal). These are smoke-scale observations, not a quality result; the contract itself is certified on the tiny CPU profile only.

## Open questions

Should downstream consumers rely on the row schema of reward_curve.json?
