# Evidence (Sprint 750, L1a)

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
