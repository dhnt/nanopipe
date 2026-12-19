# Plan: air-gap ready incremental training

Status: Sprint 765 implemented. See [operating instructions](increment.md) and [offline gate results](evidence/incremental.json).

## The ask

The owner (2026-11-30) asked for two things:
- **(a)** A one-time initial training on local legacy data, where it is faster: in the cloud or on local big compute.
- **(b)** Iterative, incremental training from a stream of incoming data, with no dependence on online or remote resources.

The term is **air-gap ready** (the owner's wording, 2026-11-30): self-contained. Every resource a run needs is local: packages, the nanochat source, model weights, the teacher, eval images and data. The network is optional, not required. Air-gap ready means a run needs no online or remote access; it does not certify a physically isolated site.

## What exists (code inspected 2026-11-30)

- **(a) already works.** The same pipeline and profiles run in the cloud (`tools/cloud/pass1.bsh`: spend caps, stage caps, restore and continue, status, pause, resume, stop, ETA) or on a local machine. A released checkpoint plus its provenance is the hand-off.
- **Continuing from a checkpoint:** `INIT_FROM`. `INIT_FROM=hf:` is accepted only by the decide stage (`accepts_external_init`).
- **Data:**
  - the training stream keeps a resumable position (`TokenStream.state_dict`);
  - MinHash dedup is in `src/nanopipe/data/minhash.py`;
  - eval and release stages exist.
- **Observability and control** (S758 P2-P5): trace, progress and ETA, local and cloud control verbs, and the human console.
- **Network touches today:**
  - `hf.fetch` (`snapshot_download` from the hub);
  - `nanopipe source` (the pinned nanochat source and the cleared code repositories);
  - `uv sync` (the package index);
  - the eval sandbox image (registry pull);
  - the teacher GGUF download.
  - The teacher itself already runs locally (llama.cpp on 127.0.0.1).

## Gap

- No single offline bundle exists, and nothing refuses a network touch when running offline.
- No way exists to take in a growing stream of new data as versioned shards.
- No stage continues the current model on new data plus a replay of old data.
- No promote or rollback with a no-regression gate exists, and no version history.
- No schedule exists for periodic increments.

## Minimal alternatives considered

- **Online learning per example:** rejected for the MVP. It is hard to evaluate and gate, and forgetting is unbounded.
- **Retraining from scratch each time:** simple, but repays the whole cost every time. Kept only as the fallback when an increment regresses repeatedly.
- **Adapters (LoRA) instead of a full fine-tune:** cheaper storage per version, but they need new model code. Not in the MVP; small models fine-tune fully in minutes.

## Scope (MVP) and non-goals

**In scope:**
- an offline bundle and an offline mode;
- local model sources;
- streaming ingest into versioned shards;
- an incremental SFT stage with replay (DPO when feedback arrives as preferences);
- a promotion gate with versions and rollback;
- a periodic schedule;
- a human-first console view of versions and increments;
- one end-to-end offline test.

**Not in scope:**
- per-example online learning;
- certifying a physically isolated site;
- federated or multi-site training;
- adapters;
- pretraining from scratch in an increment.

## Stories (bounded)

| id | story | depends on | acceptance (short) |
|---|---|---|---|
| I0 | Offline inventory | none | Every network touch is listed with its file and line, the resource and its local replacement; `NANOPIPE_OFFLINE=1` makes each one fail with exit 2, naming the resource |
| I1 | Offline bundle | I0 | `nanopipe bundle create\|verify\|install` packs a wheel cache for the locked environment, the pinned nanochat source, model weights, the teacher GGUF and the eval image (`podman save`), with a checksum manifest; install then sync with no network |
| I2 | Local model sources | I0 | `hf:` resolves from the bundle or a local mirror with its licence record kept; `local:PATH` is a model source; an offline run never contacts the hub |
| I3 | Streaming ingest | none | `nanopipe ingest` reads an inbox folder; dedup against all earlier shards (MinHash); licence and PII filters with reasons logged; append-only shards under a numbered manifest generation; provenance per row |
| I4 | Incremental stage | I3 | Continue from the current champion on the new generations plus a replay sample (`INCR_REPLAY_RATIO`); SFT, with DPO when preference rows exist; resumable; records which generations each version saw |
| I5 | Promotion gate and versions | I4 | Champion against candidate on fixed held-out suites plus a recent slice, with no-regression thresholds in the profile; `nanopipe promote\|rollback\|versions`; the last N versions kept |
| I6 | Schedule and console | I5 | A periodic increment (bashy dag or cron) through the existing control verbs; the console shows versions, increments, gate results, % and ETA (human-first, per the ruling) |
| I7 | Offline end to end | I1-I6 | In a sandbox with no network: bundle install, initial tiny training, three increments from a synthetic stream, one rejected by the gate, then promote and rollback; finishes in minutes |

## Verification and venue

- Each story runs CPU tests on the tiny profile on the dev box.
- New shapeware surfaces cover ingest, increment and versions. A shared-layer change runs the full canonical gate.
- I7 runs in the sandbox with `--network none` on the gate host, not the dev box.
- No cloud spend. A cloud proof of (a) at real size needs a separate owner approval.

## Budget

About 8 stories at the S758 P-story pace, roughly 1-2 working days with parallel workers. No paid compute in the MVP.

## Risks and how they are controlled

- **Forgetting and drift:** the replay mix, plus the fixed held-out suites in the gate.
- **Leakage from the eval into the stream:** dedup new rows against the eval suites, and refuse the overlap.
- **Label quality** (local teacher, or human feedback in the stream): two-order consistency as in S759 D1, and label_source recorded per row.
- **Disk growth:** version and shard retention in the profile.
- **Licence of incoming data:** an ingest filter with reasons, and provenance per row.

## Rollback

Every change is additive: new verbs, a new stage and a new bundle format. The existing pipeline, profiles and cloud runner keep working unchanged. Any story can be reverted alone.
