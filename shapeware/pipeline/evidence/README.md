# Pipeline evidence (Sprint 750, SH1a)

The owner approved spec v2 on 2026-11-29. The contract now covers P-01 through
P-35. The eight revised assertions are listed in `../SKILL.md` under Decisions.
The sealed `pipeline-cert.json` binds contract SHA-256
`fa96aab36bb648abbf9e8bbb380aa4718d292baf6ad830c725afbe82df695fc4`.

| Gate | Result |
|---|---|
| `bashy conform spec check` | clean |
| `judge.sh test` | 35/35 pass |
| `judge.sh cert` | PASS, 3 reference runs, no noisy assertions |
| `judge.sh mutate` | 62/62 generated mutants killed |
| `uv run --no-sync python -m pytest -q -m 'not slow'` | 111 passed, 2 skipped, 1 deselected |
| `uv run --no-sync python -m pytest -q tests/test_chain.py` | 20 passed |

The conform gates ran with `BASHY_HINTS=off` on the tiny CPU profile.
`conform mutate` generated mutants for P-01 through P-27. P-28 through P-35
use environment prefixes and produced no mutants in this conform version;
their behavior is covered by certification and `tests/test_chain.py`.
