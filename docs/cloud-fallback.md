# Cloud fallback: cost probe (H2)

**Date:** 2026-11-28. **Spend:** zero. Only dry runs were made; no instance was started.

## Dry runs

Each type was launched with `--dry-run` in one US region, on the vendor's base NVIDIA-driver deep-learning image,
with a 150 GB gp3 volume and the account's required management tags. All three returned `DryRunOperation`, which
means the request would have succeeded.

| Type | GPU | GPU memory | Host memory | On-demand price |
|---|---|---|---|---|
| g6e.xlarge | 1× L40S | 48 GB | 32 GiB | USD 1.861/h |
| g6.xlarge | 1× L4 | 24 GB | 16 GiB | USD 0.805/h |
| g5.xlarge | 1× A10G | 24 GB | 16 GiB | USD 1.006/h |

Prices are Linux, shared tenancy, from the vendor's pricing API on the date above.

## Projected pass-1 cost (an estimate, not a measurement)

Pass-1 pretraining is ~150M parameters on 3B tokens, so C ≈ 6·N·D ≈ 2.7e18 FLOPs.
The projection assumes 35% of the vendor's dense bf16 peak. That figure is not measured here; H1 and S13 measure
the real throughput on the local host. Post-training (SFT, reward model, DPO, RL rollouts) is assumed to add about
50%.

| Type | Assumed effective TFLOPS | Pretrain | Pass-1 total | Pass-1 cost |
|---|---|---|---|---|
| g6e.xlarge (L40S) | ~125 | ~6 h | ~9 h | ~USD 17 |
| g6.xlarge (L4) | ~40 | ~19 h | ~28 h | ~USD 23 |
| g5.xlarge (A10G) | ~45 | ~17 h | ~25 h | ~USD 25 |

Storage and transfer for a 150 GB volume over a few days are under USD 2.

## Recommendation

- **g6e.xlarge** is the fallback for pass 1. It is fastest and cheapest overall, and its 48 GB lets the teacher
  model and the student share one GPU.
- Pass 1 fits inside a USD 50 cap with the run stopped at USD 40. The ~300M target run (about 4× the compute)
  does not fit, and needs its own budget decision.
- Before any paid run, the owner must give explicit approval with a stated cap, and a budget alarm must be set
  to that cap. The run checkpoints often enough that stopping at the cap loses at most about 30 minutes.
- Re-check prices and quota on the day; both change.
