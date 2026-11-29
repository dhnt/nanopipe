# Ordered training and pretrain recovery

The S4 implementation (`12b6345`) stopped filling its token tensor after about
eight batches, then selected windows by step modulo that tensor. At pass1
scale, the nominal three-billion-token run would repeatedly train on the
initial roughly 0.26-million-token window. This change removes that cutoff
and modulo selection.

Stages 03–05 read the manifest's shard list in order. The reader holds one
parquet row, one encoded document, and the current batch instead of the whole
corpus or a fixed training window. It skips completed parquet row groups when
restoring a cursor. Memory scales with the largest document and batch, not
with the number of shards.

Pretrain uses adjacent next-token windows, sharing only the boundary token
between consecutive windows. It restarts at the first shard only after the
last shard is exhausted. Non-tiny metrics include `epochs`, the number of
completed corpus wraps; the one-token target lookahead can begin the next
epoch. Tiny keeps its certified metric-key set; its epoch cursor is still
available in the training checkpoint and final checkpoint metadata.

Midtrain reserves the final 10% of rows for its held-out probe, with at most
32 probe documents retained. Training consumes the remaining rows without
replacement. A seeded schedule applies the existing chat/tool template
proportions, while plain-text domain counts describe the actual source rows.
This replaces sampling one fixed 64-document pool for the entire stage.
The realized domain proportions may differ from the target weights because
source rows are no longer resampled to enforce those weights.

Longctx advances through document windows across the entire manifest. It
retains long-document tails and forwards each document separately to preserve
intra-document attention. Short documents produce shorter sequences rather
than synthetic repeats of the corpus prefix. Its curriculum, RoPE changes,
alternating training paths, and retrieval metric keys remain in place.

## Recovery

`PRETRAIN_CKPT_EVERY` sets the checkpoint interval in optimizer steps (default
1000). Stage 03 also saves at its final step. The pass1 profile explicitly sets
1000: approximately 30 minutes at 1.8 seconds per step. Throughput has not been
measured for this change; tune that interval from the actual pass1 measurement.
This is a step interval, not a wall-clock guarantee.

`runs/<profile>/03-pretrain/ckpt/training.pt` contains:

- model configuration and weights;
- Muon and AdamW state, completed step, and learning-rate schedule position;
- manifest row cursor, epoch count, remaining document tokens, and lookahead;
- CPU/CUDA RNG states, original probe loss, latest loss, and elapsed training time;
- a SHA-256 fingerprint of the manifest, every shard, tokenizer, seed, and
  relevant training/model settings.

A temporary file is flushed and atomically replaced, so an interrupted write
leaves the previous complete checkpoint usable. Re-running with the same inputs
loads that checkpoint and continues at the next step. A completed rerun does
not repeat the optimizer steps. Recovery also works if the final conventional
model export was interrupted. Changed inputs are refused with a request to use
a fresh run directory; changing only the checkpoint interval is allowed.

The conventional `model_000000.pt` and `meta_000000.json` remain the completed
stage artifacts consumed by later stages. Periodic optimizer recovery is
implemented for pretrain; midtrain and longctx still export at stage completion.

## Verification and existing contract blocker

Base: `c766007` (`origin/main` at task start). No existing assertion was edited.
Evidence for this change is under `docs/evidence/pt1/`.

New regressions exercise actual pretrain, midtrain, and longctx training loops
across three manifest-ordered shards, including a non-lexical shard order.
Other cases cover cursor restoration across row groups/shards/epochs, document
tails, empty inputs, atomic-write failure, and interruption after step 4 of 8.
The resumed model and both optimizer states must exactly equal an uninterrupted
run, even with a damaged final model export. CPU is the verification venue;
CUDA continuation and pass1 throughput have not been measured here.

The unchanged pretrain contract F-03 fails both on the base and this change.
Its three-run certification is **INCONCLUSIVE**, and mutation testing refuses
the failing baseline. F-01, F-02, F-04, and F-05 pass. This is a CLI status
contract mismatch independent of token streaming:

| F-03 expectation | Current launcher output |
| --- | --- |
| Top-level keys `profile`, `stages` | Adds `home` |
| First stage `eval`, pending | Default full chain starts with completed `data`; eval is not selected |
| No trajectories entry | Includes `trajectories` between longctx and sft |
| Numeric stage numbers `0` through `12` | String identifiers `01`, `02`, …, `05a`, …, `12` |
| Per-stage keys `name`, `number`, `done` | Also `state`, `run_dir`, `started`, `finished`, `wall_s`, `device`, `input` |

If that CLI behavior is retained, F-03 needs the current selected-chain order,
string identifiers, and expanded key sets. Dynamic paths and timing values
need open expectations. This document reports the needed changes; it does not
approve or apply them. The SH1f worker has been notified of the overlap.
