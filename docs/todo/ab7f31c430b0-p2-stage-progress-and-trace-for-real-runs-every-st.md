---
id: ab7f31c430b0
kind: feature
title: 'P2: stage progress and trace for real runs (every stage, cloud heartbeat)'
seq: 49
status: done
priority: p0
labels:
    - cloud
created: 2026-11-30T17:57:03.967495Z
assignee: claude-opus5.5
sprint: 758
sprint_id: dc94e64d-1887-5ef9-a67b-c72e2d85cdc1
sprint_title: 'nanopipe: LLM-JEPA as a swappable SFT implementation'
closed: 2026-11-30T19:00:47.577953Z
closed_by: claude-opus5.5
---

Found 2026-11-30 during the S758 P1 run (pass1-20261130T105030Z-aa97958). logs/pretrain.out and .err stay 0 bytes for the whole ~8.8 h stage; data and tokenizer logs are empty too. Cause: the src/nanopipe/stages/pretrain.py loop prints nothing; the step lives only in .resume/training.pt (1 GB), and core.stage_run writes log.txt only at the end. 12 of 17 stage modules have no print at all. The runner syncs logs/ correctly (tools/cloud/pass1.bsh i_sync). Effect: no step, loss or ETA visible during a cloud run without downloading the resume file. MVP fix: at each checkpoint interval write one flushed line (step/steps, loss, steps/s, ETA) to stderr and a small progress.json beside training.pt; same for the sft, sft_jepa and midtrain loops. Not a regression.

## Acceptance (owner ruling 2026-11-30: log/trace is a priority for real runs)

1. Every stage, Python or Bash#, appends structured events to `trace.jsonl` in its stage directory: `start`, `progress`, `end` (with `wall_s`), and `fail` (with the error).
2. Every training or generation loop reports progress through one shared helper:
   - pretrain, midtrain, longctx, sft, sft_jepa, rm, rlvr, agent_rl, dpo, distill, trajectories, decide, eval;
   - each report has step/total, loss where one exists, steps/s and an ETA;
   - the helper writes an atomic `progress.json` and one flushed stderr line;
   - reports are rate-limited by time (default 60 s; key `NANOPIPE_PROGRESS_S`), plus always the first and last step.
3. The cloud runner's status carries the running stage's latest progress, so each launcher POLL line shows step/total, loss and ETA. A stage's `logs/<stage>.err` is no longer empty while it runs.
4. Existing behaviour is unchanged:
   - checkpoints, metrics.json and DONE are as before;
   - λ=0 JEPA is still bitwise identical to the default SFT;
   - no existing shapeware assertion is edited, and new behaviour gets new numbered assertions;
   - the full shapeware gate shows no regression against the 33e4318a baseline.
5. CPU tiny-profile tests cover the helper, at least one Python loop and one Bash# stage.

## Delivered (2026-11-30): a4550a1, a32f511, 9af71cd

Deviation, accepted by the conductor: `trace.jsonl` and `progress.json` live in `NANOPIPE_HOME/trace/<profile>/<NN>-<stage>/`, beside the existing `ui-state/`, not inside the stage's run directory.
- **Reason:** existing assertions fix each run directory's exact file set: P-19, and the decide, longctx, midtrain, sft and trajectories probes.
- **Tried first:** a hidden `.trace/` failed those probes.
- **Effect:** run directories are unchanged, and the trace still reaches S3 with the home sync.
