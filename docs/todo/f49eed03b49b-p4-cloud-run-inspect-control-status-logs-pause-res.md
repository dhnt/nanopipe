---
id: f49eed03b49b
kind: feature
title: 'P4: cloud run inspect + control (status/logs/pause/resume/stop)'
seq: 51
status: done
priority: p0
created: 2026-11-30T18:04:55.239843Z
assignee: claude-opus5.5
sprint: 758
sprint_id: dc94e64d-1887-5ef9-a67b-c72e2d85cdc1
sprint_title: 'nanopipe: LLM-JEPA as a swappable SFT implementation'
closed: 2026-11-30T19:38:14.905849Z
closed_by: claude-opus5.5
---

Owner 2026-11-30: agents must be able to inspect and manage long runs from the CLI. This is the cloud side of P3, for tools/cloud/pass1.bsh runs.

## Acceptance
1. **Inspect:** `pass1.bsh status RUN_ID [--json]` reads the run's status.json from the private prefix and prints the state, the current stage, the P2 progress (step/total, loss, ETA), spend and projected spend. `pass1.bsh logs RUN_ID STAGE [--trace]` reads the synced stage log or trace.
2. **Control:**
   - `pass1.bsh pause|resume|stop RUN_ID` writes a control key under the run prefix;
   - the instance heartbeat picks it up within beat_s and applies it through the P3 local verbs;
   - pause keeps the instance and resume continues; stop ends the chain gracefully, syncs and terminates.
   - The existing `terminate` stays as the hard stop.
   - Every action is logged in run.log and status.json.
3. **Spend safety:** a paused run still counts against the spend stop and the wall cap, and the POLL line shows `paused`.
4. **Tests:** CPU tests with the AWS calls faked cover command parsing, control-key round trip, and heartbeat handling. No cloud spend. pass1.bsh --help documents the verbs.
5. **Run ETA (owner, 2026-11-30).**
   - status.json and `pass1.bsh status RUN_ID [--json]` carry the run's `eta`: likely and latest finish times, built from the P3 chain ETA.
   - The latest finish is bounded by the wall cap, and the spend at the likely finish is projected too.
   - The launcher's POLL line appends `eta=<likely> latest=<latest>`.
   - A follow-up job reports its own ETA through the same fields.
