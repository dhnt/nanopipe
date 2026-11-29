# SH1e delivery evidence

Implementation: `de6ccdc`, based on `7b7f584` after SH1a and SH1b acceptance.
Venue: macOS arm64, Bashy `345f01d`, conform `0.1.1`, Python 3.11, CPU/tiny.
All gates ran with `BASHY_HINTS=off`. No real container, model service, GPU or
paid host was used. HTTP tests used an ephemeral loopback server; container
transport tests used a fake runtime.

The adapter implementation is delivered, but the full story acceptance gate is
**not green**. Nine surfaces passed three-run certification without noisy
assertions and killed all 168 generated mutants. Six surfaces have inherited
baseline failures, independently reproduced from a `git archive 7b7f584`
checkout without the adapter changes. Those failures prevent mutation scoring;
no claim of mutation coverage is made for them. The conductor was notified
through `conductor:750` during the run. The existing canonical surface evidence
was preserved; this directory records the new attempt.

| Surface | Cert (3 runs) | Mutate |
|---|---|---|
| pipeline | PASS | 62/62 killed |
| data | INCONCLUSIVE | baseline F-03, F-05 failed |
| tokenizer | INCONCLUSIVE | baseline F-03, F-05 failed |
| pretrain | INCONCLUSIVE | baseline F-03 failed |
| midtrain | PASS | 22/22 killed |
| longctx | PASS | 22/22 killed |
| trajectories | INCONCLUSIVE | baseline F-03 failed |
| sft | PASS | 29/29 killed |
| rm | PASS | 5/5 killed |
| dpo | PASS | 5/5 killed |
| rlvr | INCONCLUSIVE | baseline F-01 failed |
| agent-rl | PASS | 5/5 killed |
| distill | PASS | 8/8 killed |
| release | PASS | 10/10 killed |
| eval | INCONCLUSIVE | 11 baseline assertions failed |

Each surface folder contains the raw cert JSON, mutation result, and spec-check
log. `summary.json` is the machine-readable index. `baseline/` contains the
untouched-source reproductions (one contract run per surface; RLVR uses its
three-run gate). The exact failing assertion sets match the new gate.

Inherited failures requiring follow-up:

- Data/tokenizer/pretrain F-03: status reports eval as done, while the contracts
  expect false. Data F-05 expects refusal after deleting the seed manifest, but
  the current launcher rebuilds successfully. Tokenizer F-05 has changed error
  text (`tokenizer: missing data input`).
- Trajectories F-03: `metrics.impl=default` adds a 24th metric key; the contract
  expects 23. The original stage adds `impl` whenever `NANOPIPE_IMPL` is set.
- RLVR F-01: the launcher appends the missing DONE path; the contract expects
  the old exact diagnostic without that suffix.
- Eval E-01/E-05: `run eval` is refused as an unknown stage after eval was
  removed from the registry. The resulting missing metrics also fail
  E-06/E-07/E-08/E-09. E-11 through E-15 fail because command-form eval loses
  caller EVAL_* overrides in the launcher's Python fence. All eleven failures
  reproduce without these adapters.

Validation:

- `BASHY_HINTS=off uv run --no-sync python -m pytest -q`: **129 passed,
  3 skipped**, 483.13 seconds. This includes the real tiny-chain test and all
  pipeline rungs. Skips: optional real OCI image and the two store-dependent
  tests. See `tests.log`.
- Final adapter suite: **9 passed**, 6.42 seconds (`adapters-tests.log`). Two of
  these tests were added after the full-suite run. Coverage includes real
  Bash# request/response files, HTTP retry/auth/model payloads, judge ranking,
  argv/environment/cwd preservation, byte limits, universal newlines, timeout
  versus exit 124, named-container removal, named-volume lifecycle routing,
  and the scoped Python transport-import restriction.
- `bashy --bashsharp shapeware/index.bsh check`: all **15** surface specs pass
  (`spec-check.log`). All three new adapters pass `bashy --bashsharp --check`.
- Production Python audit: no HTTP transport imports and no direct OCI process
  calls in the scoped modules. `git diff --check` and Python compileall pass.

Replay in a prepared checkout (`uv sync --extra cpu --extra test` and
`./nanopipe source`), with `IMPL` set to its absolute root and
`PATH=$IMPL/.venv/bin:$IMPL:$PATH`, `PYTHONPATH=$IMPL/src`, `DEVICE=cpu`,
`OMP_NUM_THREADS=1`, `BASHY_HINTS=off`:

- RM/DPO/RLVR/agent-RL: from the surface folder, `sh gate.sh cert` and
  `sh gate.sh mutate`.
- Pipeline/eval: create `.shapeware/bin/nanopipe` as a forwarding launcher to
  `$IMPL/nanopipe`, then `sh judge.sh cert "$PWD/.shapeware/bin"` and
  `sh judge.sh mutate "$PWD/.shapeware/bin"`.
- Other surfaces: prepend the surface folder to PATH, then use
  `bashy conform cert --contract CONTRACT.md --reference-cmd "$IMPL/nanopipe" --candidate-cmd "$IMPL/nanopipe" --bin nanopipe --runs 3 --dir "$PWD" --timeout 120s --fresh-home --out cert.json`
  and `bashy conform mutate CONTRACT.md --dir "$PWD" --timeout 120s --fresh-home --json`.

Native Windows and real OCI behavior are not claimed from simulated argv tests.
The conductor still needs to resolve/reconcile the six inherited surfaces,
rerun those gates, and perform the requested GPU-host smoke run with these
adapters. No deployment or push was performed.
