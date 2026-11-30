---
name: nanopipe-decide
description: Train the calibrated typed-decision side stage (06b-decide) on the tiny SFT run and answer one yes/no, choice or score question with nanopipe decide --json, refusing invalid questions, a missing run and unbuilt heads.
metadata:
  type: shapeware
  implementation: https://github.com/dhnt/nanopipe
  reference-commit: 0ca78299d9a9230e153c9b0fc6fd2d1e9fbc9184
  shapeware: "0.1"
---
# nanopipe decide

Type: shapeware (v0.1), lifted repository surface.

This folder specifies the **decide** surface of **dhnt/nanopipe**, reference
commit `0ca78299d9a9230e153c9b0fc6fd2d1e9fbc9184`: the side stage `06b-decide`
(`nanopipe run decide`), which trains a calibrated typed-decision head on a
checkpoint, and the command `nanopipe decide --profile P --json < question.json`,
which answers one typed question (yes/no, choice or score) with that decider and
prints its probabilities and the chosen answer.
The behaviour is [CONTRACT.md](CONTRACT.md), with [features.yaml](features.yaml)
and runnable observation recipes and inputs under [examples/](examples/).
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
`decide-probe` contains observation/setup logic only; it invokes nanopipe through
PATH so conform can substitute the candidate launcher. Each assertion makes an
isolated tiny fixture and removes it when done. The local test venue is macOS
arm64, Python 3.11.14, PyTorch 2.9.1, bashy with Bash# and conform, and pinned nanochat
`92d63d4e8bb4df75c3b71618f31ddde2378b2bcd`. A prepared CPU Python environment and
cached upstream source are prerequisites. Certification needs no network, GPU,
model service or large model download: the tiny profile trains on the committed
sample `data/decide/sample.jsonl` over the fixture's SFT checkpoint in seconds.
`IMPL` identifies the implementation root. The effect cap covers local reads,
writes and execution. Source acquisition is a separate lifecycle operation with
declared net effect; it is not part of tests.

## Venue

Tiny profile, CPU only: one stage run takes a few seconds and one `nanopipe decide`
call about two seconds (mostly interpreter and model loading). No GPU smoke or
quality result is part of this surface; accuracy and calibration on real data are
Sprint 759 D3.

## Known issues

None observed in the certified tiny scope. Exact coverage and omissions are in
CONTRACT.md. The text form of `nanopipe decide` (without `--json`), `--run DIR`,
and a Hugging Face backbone (`INIT_FROM=hf:<org>/<name>@<sha>`) are covered by the
repository's unit tests, not by this contract.

## Open questions

- Should the metric key set stay closed, given that the `rows_workload_*` and
  `rows_label_source_*` keys follow the data sample?
- Should `nanopipe decide` accept a batch of questions (JSONL) in one call, to
  amortize model loading?
- A blind rebuild and standalone-folder drill have not been performed; what band should the owner measure?
