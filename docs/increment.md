# Incremental training

Use the same profile and tokenizer as the initial run. Keep the initial
completed release under the run home, or set INCR_BASE to a completed
Nanopipe run directory containing DONE and ckpt/ before the first increment.
For an air-gapped installation see [bundle.md](bundle.md).

```sh
export NANOPIPE_OFFLINE=1
./nanopipe ingest ./inbox --profile tiny
./nanopipe run increment --profile tiny
```

Each batch of [feedback](ingest.md) needs training rows and at least one
recent held-out example. The stage snapshots the base once as v0. Each
subsequent candidate starts from the active champion and records the parent,
new generation numbers, cumulative training generations, replay count,
seed and input fingerprint. With no new generations the stage skips training.

Set INCR_REPLAY_RATIO to the target fraction of replay rows (default 0.2,
range 0 inclusive to 1 exclusive). Sampling rounds up and caps at available
history. First use draws from SFT_GENERAL_DATA or the tiny general fixture.
Subsequent runs sample from the champion's own history. Only training rows
participate in assistant-only SFT and preference pairs also get DPO updates.
INCR_LEARNING_RATE and INCR_BATCH_SIZE default to SFT_LEARNING_RATE and
BATCH_SIZE. DPO_BETA defaults to 0.1.

Use `./nanopipe start increment` for detached execution. Use
`./nanopipe status increment --json`, `pause increment`, `resume increment`,
`logs increment` or `stop increment` with the same profile. Graceful pause
and stop save optimizer, model, step and random state. Restore the same
settings before resuming. Later inbox arrivals wait for the next increment.
