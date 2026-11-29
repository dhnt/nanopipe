# Evidence (Sprint 750, SH1b / story 25)

Base: origin/main `0ac5a5c`; implementation commit `93f83d8`. Only the eval surface changed. CPU, tiny,
BASHY_HINTS=off; no GPU, benchmark downloads, or real OCI launch.

- Spec first: implemented `general-suites`, added `eval-home-cleanup` and
  E-11 through E-17. E-01 through E-10 remain byte-for-byte unchanged.
- `bashy dag -f dag.md check`: all 15 indexed surfaces pass spec checks.
- `bashy dag -f dag.md cert`: PASS; 17/17 assertions, three reference runs,
  zero noisy assertions. `eval-cert.json` is the sealed final report; its
  contract digest was independently checked against CONTRACT.md.
- Mutation follow-up: the conductor's review authorized repairing E-17 only.
  It now uses an external Python command, verifies the judge-supplied TMPDIR
  exists and DONE/metrics confirm evaluation completed, then checks for leaked
  homes. E-01 through E-16 remain unchanged. A direct negative probe confirms
  a planted np-home-* directory and missing DONE each fail the assertion.
  `bashy dag -f dag.md mutate`: PASS, 26/26 killed, zero survivors, including
  both E-17/output and E-17/exit. The sealed cert digest matches the repaired
  contract; all 17 assertions pass in each of three runs, zero noisy.
- `uv run --no-sync python -m pytest -q -m "not slow"`: 104 passed,
  2 skipped, 1 deselected. Separate `tests/test_chain.py`: 1 passed.
- New unit regressions cover pinned cache reads, unavailable data, item
  caps, numeric-answer scoring, correct/wrong code in the test runner,
  refusal of unsafe local execution outside tiny tests, and HumanEval's
  prompt imports for both complete functions and body continuations.

Tiny uses three authored items per suite, with two selected by E-12.
These are plumbing checks, not benchmark-quality measurements. Dataset
file listings at the R0 revisions were checked (metadata only); full-data
execution and the OCI engine were not exercised on this venue. Normal
code evaluation requires EVAL_OCI_IMAGE and uses the existing OCI runner;
E-12 explicitly opts into the UNSAFE local backend for tiny testing only.

CORE is the R0-cleared MMLU/ARC-Easy/ARC-Challenge subset, evaluated by
nanochat.core_eval with zero shots and item-weighted accuracy. It is not
the full DCLM centered metric. HumanEval/MBPP rows and tiny samples are
stored exclusively in eval paths. Todo is explicitly skipped for bashy
issue 47152899; KI-2 is closed in SKILL.md and E-17 guards HOME cleanup.

Tool observations (reported to conductor:750): bashy 345f01d emitted
nonblocking effect-cap diagnostics for `nanopipe`/`sh` (unknown effects)
and `chmod` (priv) during the declared DAG lifecycle. The targets still
executed; gate results were inspected rather than trusting exit status.
Installed conform 0.1.1 has no mutation sharding; this run uses the
unsharded lifecycle target. Assignment-prefixed assertions E-11, E-12, E-14 and E-15 still receive no mutants from this conform version; this coverage limitation has been reported to the conductor.

The old shard logs below are historical; only `eval-mutate.log` describes
the expanded contract. An initial mutation run was interrupted before
reporting so final evidence could cover the HumanEval import regression.

## Historical L1a evidence

Gate run on 2026-11-29 on the certification venue (macOS, arm64, CPU only, tiny
profile) against the reference at commit
`6b2405b2a6b9bf1bf130dd8091427a24e4c44ae0`. Contract: E-01 to E-10.

| Target | Result | Wall |
|---|---|---|
| `check` | `conform spec check` clean | <1 s |
| `test` | E-01 to E-10 PASS | 55 s |
| `cert` | PASS, 3 runs, none noisy (`eval-cert.json`, contract sha256 `b5a49acb…` = this CONTRACT.md) | 211 s |
| `mutate` | strength 20/20 in two shards, 10/10 each (`eval-mutate-shard0-of-2.log`, `eval-mutate-shard1-of-2.log`) | 637 s and 635 s, in parallel |

`check`, `test` and `cert` used `bashy conform` (bashy 5.3.0 dev build 345f01d,
conform 0.1.1). The mutation run would take about 20 minutes unsharded (22
contract runs of about 55 s; each of the two evaluations in a run waits 20 s
in the todo preflight, known issue KI-1), and the installed bashy's
`conform mutate` has no `--shards`. It was therefore run with the standalone
`conform` built from the version bashy main pins
(`github.com/dhnt/conform` at `e85d16bd733d`):

    CONFORM=/path/to/conform MUTATE_ARGS='--shards 2 --shard K' \
        MUTATE_TAG=shardK-of-2 sh ./judge.sh mutate "$PWD/.shapeware/bin"

Not run: the standalone proof and a rebuild from the spec (see `SKILL.md`,
open question 9).
