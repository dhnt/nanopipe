---
id: 286afde43006
kind: feature
title: 'P7: active stage blinks; one common progress bar with overall % and stage %, real ETA'
seq: 56
status: todo
priority: p1
created: 2026-11-30T20:49:50.510024Z
sprint: 758
sprint_id: dc94e64d-1887-5ef9-a67b-c72e2d85cdc1
sprint_title: 'nanopipe: LLM-JEPA as a swappable SFT implementation'
---

Owner shaping 2026-11-30, viewing the console: 'instead of the current swinging bar -- change it to: blinking outer circle on the active stage (circle with number) and a common bar with real eta, i.e percentage of overall progress and the percentage of the stage'.

## Acceptance
1. **No per-circle bars.** Circles show no progress bars.
2. **The active stage.** The running stage's circle gets a blinking outer ring. A paused stage gets a steady ring (no blink). With prefers-reduced-motion the ring does not animate.
3. **One common bar** under the chain shows:
   - overall progress in percent;
   - the active stage's name and its percent (step/total);
   - the run's real ETA (likely and at latest, local time), as already shown in the header.
4. **Overall percent is time-weighted, from the ETA data.** It is done time / (done time + remaining likely time):
   - done time is the done stages' wall_s plus the running stage's elapsed time;
   - remaining time is from nanopipe eta.
   - When any selected stage's estimate is unknown, the bar says so and shows the stage percent only. No fake precision.
5. **Data.** Every number comes from existing CLI JSON (status --json --all, eta --json). Any new derived field and its CLI source go in the docs/ui.md parity table.
6. **Spec.** New numbered ui assertions record each behaviour, each failing on the previous page; no existing assertion edited. UI-08 (per-circle bar) is superseded: leave its text, add a new assertion stating the new rule, and note the supersession in features.yaml (do not edit UI-08's expected output; if it can no longer pass, record that it is retired by this story, with the owner quote). Tests cover the percent math, including unknown.
