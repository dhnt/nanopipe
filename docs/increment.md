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

## Gate and rollback

```sh
./nanopipe promote --profile tiny --json
./nanopipe versions --profile tiny --json
./nanopipe rollback --profile tiny --json
```

Promotion evaluates the pending candidate against its parent. The score is
mean assistant cross entropy in nats per target token, lower is better. The
three fixed held-out suites (bash, bashsharp, todo) must each meet
INCR_FIXED_TOLERANCE. Recent held-out rows from the new generations must
meet INCR_RECENT_TOLERANCE. Each limit is the largest allowed increase.
Both default to zero. Tiny uses 0.05 for plumbing tests. These checks measure
prediction loss, not whether generated code executes correctly.

Promotion exits 0 on acceptance, 3 on a measured regression and 2 on missing
or invalid evidence. An incomplete evaluation stays pending. A rejection
keeps the champion and the gate record, drops rejected weights and excludes
those generations from subsequent training and replay. Rolled-back feedback
also stays out of automatic retries. Submit corrected examples as new,
distinct feedback. The journal retains provenance after checkpoint pruning.

The champion pointer selects the next training parent. The JSON path names
its run directory for downstream use. Promotion does not redeploy or restart
a serving process. INCR_KEEP (default 3, minimum 2) controls retained approved
checkpoints. Rollback defaults to the current version's parent, or pass an
explicit retained version such as `rollback v1`. A single per-profile lock
serializes training, promotion and rollback.

## Periodic operation

For an hourly check, use this cron entry after setting PATH to include bashy.
Replace both example paths and export NANOPIPE_HOME if it differs from the
checkout's .nanopipe directory.

```cron
0 * * * * cd /opt/nanopipe && PROFILE=tiny INCR_INBOX=/srv/feedback bashy dag -f increment.dag.md scheduled-increment
```

The task runs `./nanopipe tick /srv/feedback --profile tiny --json` offline.
It starts a detached increment only when both splits are ready. It leaves
paused, failed, stopped or active work alone. A pending candidate waits for
the operator's `promote` command. The next tick after a gate decision can
start another increment. Run `./nanopipe ui --profile tiny` for the local
console. No scheduler is installed by the bundle.
