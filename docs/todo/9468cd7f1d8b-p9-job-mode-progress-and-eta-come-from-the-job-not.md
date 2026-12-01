---
id: 9468cd7f1d8b
kind: task
title: 'P9: job-mode progress and ETA come from the job, not the restored home'
seq: 68
status: done
priority: p1
labels:
    - nanopipe
    - cloud
created: 2026-12-01T03:45:46.131967Z
assignee: claude-opus5.5
sprint: 758
sprint_id: dc94e64d-1887-5ef9-a67b-c72e2d85cdc1
sprint_title: 'nanopipe: LLM-JEPA as a swappable SFT implementation'
closed: 2026-12-01T05:05:04.385034Z
closed_by: claude-opus5.5
---

Found 2026-11-30 19:45 PST in the J3+D3 session (run pass1-20261201T032618Z-9108cb8). During the j3-default eval, status showed step=7/7, eta 0h00m and a likely finish at 03:45Z, while the eval had about 20 minutes left.
Root cause (two parts):
(1) i_progress in tools/cloud/pass1.bsh reads only $NANOPIPE_HOME/trace, which in job mode is the restored home. Its newest progress.json is the last eval of the earlier run (7/7). The arms write their trace in their own homes under PASS1_JOB_SCRATCH.
(2) tools/cloud/jobs/ab-758-759.bsh never calls the runner's eta(), so job.eta is never written and the run ETA falls back to the stale stage progress.
Acceptance:
- In job mode, i_progress takes the newest progress.json across the run home and $PASS1_JOB_SCRATCH/*/home/trace.
- The A/B job reports eta LIKELY LATEST after every step, from the measured walls of finished steps of the same kind (with a stated default before any has finished).
- Tests: a stale restored progress file must not win over a newer one under the job scratch; and the job's eta arithmetic.
- Fast suite green. Owner rule: observability gaps are in-sprint priority.
