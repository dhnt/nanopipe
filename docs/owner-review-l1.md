# Owner review (gate 1) for the shapeware lift (L1)

Sprint 750, phase 2. Each surface in `shapeware/` is lint-clean (`index.bsh check` passes on all 15) and certified on the tiny CPU profile (`conform cert` 3 runs, `conform mutate` all mutants killed; evidence in each surface or in its story).
This page collects every open question the specs raise, so the owner can settle them in one pass. Answer per item (or "accept the spec's current rule"); the shaping round (SH1) turns the answers into spec changes.
**58 questions across 15 surfaces.**


## agent-rl (1)

1. Which episode fields should downstream consumers rely on, and should local-backend use require explicit opt-in beyond selecting tiny?

## data (5)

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

## distill (2)

- Should the contract require the distill checkpoint metadata schema beyond file presence?
- Should a later drill establish a measured lifecycle band?

## dpo (1)

1. Should a fixture run that only has degenerate self-pairs continue to publish a completed checkpoint?

## eval (9)

1. **The todo suite never runs on the certification venue (KI-1).** In a throwaway HOME the first `bashy todo` call builds a helper with the Go toolchain and needs the network; it takes 50 to 70 seconds, the preflight gives it 20, so every evaluation waits 20 seconds and skips the suite. Should the preflight be given a prepared HOME, a longer limit, or an explicit switch to skip it? As it stands the contract cannot assert a todo score anywhere, and the feature `todo-suite` is `tbd`.
2. **Leftovers of the preflight (KI-2).** The timed-out preflight leaves a `np-home-*` folder with read-only files in `TMPDIR`, and the build it started may keep running. Is cleaning these up in scope for the stage?
3. **Only one eval run directory per profile.** `nanopipe eval RUN_DIR` writes to `runs/<profile>/00-eval/` whatever it evaluated, so evaluating the sft run replaces the record of the pretrain run. Should the command form write beside the run it read, or only print?
4. **The default input of the stage form** is the pretrain run. In the chain, eval is most useful after each later stage; should the dag's `eval` target take the run to score (today: `NANOPIPE_EVAL_RUN`), and should it require anything?
5. **`--seed` in the command form.** The stage form takes `--seed`; `nanopipe eval RUN_DIR` does not and always uses the profile's seed. Intended?
6. **A failed evaluation after a good one** (for example an unknown `EVAL_GENERAL` name) removes `DONE` and `log.txt` but leaves the earlier `metrics.json`. Should a failed run also remove or mark the stale record?
7. **General suites (feature `general-suites`)** are not asserted: they need downloaded benchmark data, which the tiny venue forbids. Which venue certifies them, and with what cached sample?
8. **Mutation time.** One contract run holds two evaluations (stage form and command form), about 55 seconds in all because of KI-1, so the 20 mutants take about 20 minutes unsharded. The installed bashy's `conform mutate` has no `--shards`; the certification below used the standalone conform at the version bashy main pins. If KI-1 is fixed the run drops to about 10 seconds.
9. **The repository URL** for a standalone copy is unknown, as in the pipeline surface (its open question 1); the standalone proof was not run.

## longctx (3)

- Should future compatible metric keys be allowed, or should the exact key set remain versioned?
- A blind rebuild and standalone-folder drill have not been performed; what band should the owner measure?
- Should nested curriculum and retrieval probe schemas receive separate structural assertions?

## midtrain (3)

- Should future compatible metric keys be allowed, or should the exact key set remain versioned?
- A blind rebuild and standalone-folder drill have not been performed; what band should the owner measure?
- Should the nested mix and CORE probe schemas be frozen separately from the top-level metric keys?

## pipeline (10)

1. **The repository URL.** The folder cannot name a public URL for the implementation: this checkout has no remote. The `source` step needs `NANOPIPE_REPO` when the folder stands alone. Which URL should `metadata.implementation` and the step pin? The standalone proof (runbook step 13) was not run for the same reason.
2. **Message of a missing-data refusal (KI-1).** Should `run tokenizer` and `run data` without a manifest say `missing data input` like `pretrain` does? The contract leaves the text open until this is decided.
3. **`data` on the tiny profile needs the fixture (KI-2).** The plan says `data` has no input. Is "tiny `data` re-mixes the fixture's seed shards" the intended rule, or should `run data --profile tiny` work on an empty home?
4. **The default home (KI-3).** Should `run` resolve a relative or unset `NANOPIPE_HOME` against the caller's directory like the other commands, or should every command refuse a relative home?
5. **The side stage in `stages` and `status` (feature `side-stage-status`).** `run trajectories` works and the dag chain has a `trajectories` target, but the stage table and status omit it. Add it (with number `05a`), or keep the table to the thirteen numbered stages?
6. **Environment overrides (feature `env-overrides`).** The rule is stated in the contract but not asserted, because a command that starts with `KEY=value` gets no mutant from the judge. Assert it anyway, or leave it to the stage surfaces that depend on it?
7. **The dag chain must run from the repository root** (`./nanopipe` in every target). Is that a rule of the surface, or should the targets locate the launcher themselves?
8. **`sft` and the trajectories.** The dag's `sft` target requires only `longctx`; it does not require `trajectories`. Is that intended for every profile?
9. **Where `.shapeware/` is ignored.** The runbook asks for `.shapeware/` in the root `.gitignore` and a line in the files agents read first. Those files are outside this story's ownership, so `shapeware/.gitignore` carries the ignore rule and nothing was added to the README.
10. **`shapeware/apps` has 15 lines, not 14**: the pipeline surface plus fourteen stage surfaces (the thirteen numbered stages and the side stage `trajectories`, which L1c lifts).

## pretrain (5)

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

## release (3)

- Should a repeated `stop` become idempotent? The reference exits 2.
- What implementation or interoperability target should close the GGUF gap?
- Should a later drill establish a measured lifecycle band?

## rlvr (2)

1. Should downstream consumers rely on the row schema of reward_curve.json?
2. **Exhausted dynamic sampling.** When no prompt has a pass rate in 0.1-0.8 (a weak policy), the stage refuses to publish DONE by default (the S10 design). The smoke profile sets `RLVR_ON_EXHAUSTED=pass`, which records `dynamic_sampling_exhausted=1`, stops updating and hands the checkpoint on. Keep `fail` as the default, or make `pass` the default for every profile? (Found in the S13 clean run.)

## rm (1)

1. Should the two pair splits and the separate reward checkpoint layout be stable interfaces for external scorers?

## sft (4)

- Should future compatible metric keys be allowed, or should the exact key set remain versioned?
- A blind rebuild and standalone-folder drill have not been performed; what band should the owner measure?
- Should tiny SFT consume newly generated stage-05a trajectories instead of its checked-in fixture?
- Are preference-pair side files intended for SFT? The reference produces none.

## tokenizer (5)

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

## trajectories (4)

- Should future compatible metric keys be allowed, or should the exact key set remain versioned?
- A blind rebuild and standalone-folder drill have not been performed; what band should the owner measure?
- Should OCI/real-teacher serving and held-out leakage fixtures become separate surfaces?
- Should stage order continue to mean tokenizer availability only, independent of longctx?


## Owner decision (2026-11-29)

Answered through the bashy form `nanopipe-owner-review`: **all 58 questions: accept the spec's current rule** (no change notes). Overall: **yes**, the shaping round (SH1) may start on these specs. Gate 1 is passed for all 15 surfaces.
