---
id: 48f1398cbfaf
kind: feature
title: 'P3: stage states, notes and control (CLI first, simple UI)'
seq: 50
status: done
priority: p0
created: 2026-11-30T18:04:54.938258Z
assignee: claude-opus5.5
sprint: 758
sprint_id: dc94e64d-1887-5ef9-a67b-c72e2d85cdc1
sprint_title: 'nanopipe: LLM-JEPA as a swappable SFT implementation'
closed: 2026-11-30T20:09:43.763951Z
closed_by: claude-opus5.5
---

Owner 2026-11-30: the pipelines are primarily for agents (long process), but a simple UI is built for humans too. (a) A simple UI with a visual indicator of each stage's state, plus a brief note explaining the state and the algorithm used. (b) Every stage and state has CLI support, so agents can inspect and manage it (start/stop/pause/resume). Details are left to the conductor. Builds on P2 (ab7f31c4: progress.json, trace.jsonl).

## Acceptance
1. **Notes in YAML:** each stage implementation in stages/stages.yaml carries a one-line `note` naming its algorithm (e.g. pretrain: next-token CE, Muon on matrices + AdamW, warmup-stable LR; sft jepa: CE + lambda x JEPA cosine loss on paired views). `nanopipe stages --json` exposes it.
2. **Stage states and inspection:** a stage has exactly one state among pending, running, paused, stopped, done, failed, skipped, refused. `nanopipe status [STAGE] --json` adds `state` plus the latest progress (step/total, loss, eta_s) and the trace tail. `nanopipe logs STAGE [--follow] [--trace]` prints its log or trace.
3. **Control verbs:**
   - **Run and start:** `nanopipe run STAGE`, plus `nanopipe start STAGE|--chain` (detached, pid recorded).
   - **Pause:** `nanopipe pause STAGE` asks the running stage, through a control file read by the P2 progress helper, to save its resume point and exit with state `paused`.
   - **Resume:** `nanopipe resume STAGE` continues from the resume point. A stage without one reruns from the start, and says so.
   - **Stop:** `nanopipe stop STAGE [--now]` is graceful by default; `--now` sends a signal.
   - **JSON and exit codes:** every verb has `--json` and distinct exit codes (e.g. 3 for not running).
4. **UI:**
   - each circle shows its state by colour and icon (text too, for accessibility);
   - a running stage shows a progress bar and an ETA;
   - the details panel shows the stage note and the state's meaning;
   - pause/resume/stop buttons call the same code paths as the CLI;
   - the page refreshes itself while something runs;
   - every new field and action is added to the docs/ui.md parity table with its CLI path (UI to CLI parity: no UI-only action).
5. **Tests and gate:**
   - CPU tiny-profile tests cover pause, then resume, of a resumable loop (pretrain tiny) to the same final checkpoint as an uninterrupted run, plus stop and the state transitions;
   - new numbered shapeware assertions on the ui and pipeline surfaces, with no existing assertion edited;
   - the full gate shows no regression against the 33e4318a baseline.
6. **Run ETA is data (owner, 2026-11-30: "the eta could be queried and be shown on the ui").**
   - `nanopipe status --json` carries a chain-level `eta` object. It holds a `likely` and a `latest` finish time (ISO-8601 UTC), plus remaining seconds and a per-stage breakdown with each estimate's basis.
   - **Basis, in order:**
     1. the running stage's measured step rate (P2 progress);
     2. the same stage's recorded wall_s from earlier runs of the same profile;
     3. the stage cap or a declared estimate in YAML, as the upper bound.
   - Each estimate is labelled `measured`, `history` or `cap`, so an unknown is visible as one, never a fake precision.
   - `nanopipe eta [--json]` prints it.
   - The UI header shows "likely HH:MM, at latest HH:MM" in the viewer's local time and a per-stage ETA on each circle, updated while it runs.
