---
id: 1145634f7916
kind: feature
title: 'UI1: Pipeline console: stage circles, progress, details (one-way CLI parity)'
seq: 28
status: done
priority: p2
labels:
    - nanopipe
    - ui
created: 2026-11-29T15:48:49.576506Z
assignee: codex-gpt6-sol
sprint: 750
sprint_id: f4ffc26c-98a7-5e48-b7dc-5f8e06198782
sprint_title: 'nanopipe: small frontier-shaped LLM pipeline in Bash#'
closed: 2026-11-29T19:48:08.240059Z
closed_by: claude-opus5.5
---

Owner request (2026-11-29): a simple UI console that shows the pipeline and its progress. Depends on: SH1a (stage registry with order, impl and a short description per stage; the Bash# CLI; `nanopipe stages --json` and `nanopipe status --json` for the selected pipeline). Starts after SH1a is accepted.

What it shows:
- The selected pipeline for a profile (and PIPELINE/STAGES), drawn as a row of small circles, one per stage in order, with the side stage 05a drawn off the main line. Each circle's colour shows its run state: not run, running, done, failed, refused, skipped by selection. Overall progress: the current stage, elapsed time, stages done of total.
- Clicking a circle opens a details panel: stage name and number, run status, started/finished and wall time, device, the implementation used (`impl`, the algorithm), the input it read, its key metrics (from metrics.json), a brief explanation (one or two sentences, from the registry's description field), and the exact CLI commands for that stage (run it, show its status, evaluate its checkpoint), ready to copy.
- It refreshes itself while a run is in progress (polling about every 2 s is fine).

One-way parity (owner rule: every UI action has a CLI path; not the reverse):
- Everything the page shows comes from the CLI's JSON (`nanopipe stages --json`, `nanopipe status --json`, a stage's metrics.json); add any missing field to the CLI first, then show it.
- If the page offers actions (for example run a stage, run the chain, stop), each one runs the same `nanopipe` CLI command and shows that command. No action exists only in the UI.
- A test lists every field and action the page uses and checks that each maps to a CLI command or JSON key; docs/ui.md has the same table.

How it is built (owner rules: composition in YAML/JSON, glue in Bash#):
- `nanopipe ui [--profile P] [--port N]` (a Bash# CLI verb) serves the page on loopback only and registers it as a bashy app tile (`bashy app add nanopipe --port N` or a static-site tile), so it appears in the bashy apps console; `nanopipe ui --stop` stops it.
- The server or bridge is Bash#; the page is one small HTML/CSS/JS file with no framework and no external CDN, works offline, and is accessible (keyboard focus on circles, text labels, not colour alone).
- Prefer an existing bashy desk surface or app mechanism if it fits (say which and why); if bashy lacks something this needs, stop and tell the conductor (bashy dogfood rule).

Shapeware: add a `ui` surface (shapeware/ui/) or extend shapeware/pipeline with `ui` assertions on the page's accessible inventory (one circle per selected stage, the details panel's fields) plus the parity table; `conform spec check` clean; cert 3 runs and mutate all killed on the tiny profile with BASHY_HINTS=off.

Acceptance: on the tiny profile, `nanopipe ui` shows the chain, the circles change state while `nanopipe chain` runs, clicking each circle shows the details above with the stage's impl and description, the parity test passes, the page appears as a bashy app tile, and `nanopipe ui --stop` cleans up. Venue: this machine, CPU, tiny profile; no GPU.

Common rules: start from origin/main; commit trailers Sprint: #750, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.
