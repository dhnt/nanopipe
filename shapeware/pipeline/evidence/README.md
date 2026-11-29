# Evidence (Sprint 750, L1a)

Gate run on 2026-11-29 on the certification venue (macOS, arm64, CPU only, tiny
profile) through this folder's dag targets, against the reference at commit
`6b2405b2a6b9bf1bf130dd8091427a24e4c44ae0`. Judge: `bashy conform` (bashy
5.3.0 dev build 345f01d, conform 0.1.1). Contract: P-01 to P-27.

| Target | Result | Wall |
|---|---|---|
| `check` | `conform spec check` clean | <1 s |
| `test` | P-01 to P-27 PASS | 10 s |
| `cert` | PASS, 3 runs, none noisy (`pipeline-cert.json`, contract sha256 `d4c890fe…` = this CONTRACT.md) | 38 s |
| `mutate` | strength 62/62 (`pipeline-mutate.log`) | 617 s |

Not run: the standalone proof (a copy of this folder outside the checkout),
because the repository has no URL to clone from yet, and a rebuild from the spec.
