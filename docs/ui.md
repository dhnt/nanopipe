# Pipeline console

## Design principle

The console is the human surface. It is designed for people to understand and navigate a long run at a glance: dark and light themes, a visual stage chain with the active stage marked, overall and stage percent with a real ETA, plain full names and explanations, and links to inputs and outputs. Agents use the CLI: every console action has a CLI path, and the reverse is not required.

Run `nanopipe ui --profile tiny --port 8766`, then open the printed loopback URL or the Nanopipe tile in `bashy app serve`. `nanopipe ui --stop` stops the server and removes the tile. The page polls every two seconds. It has no external assets or framework. `bashy app add --port` is used because the page needs a live CLI bridge; a static site tile cannot update run state. Bash# composes the CLI JSON for each request. Its embedded Python supplies loopback HTTP transport and reads the stage's `metrics.json`.

`PIPELINE`, `STAGES`, `INIT_FROM`, and `NANOPIPE_HOME` are captured when the UI starts. Restart the UI to change the selection. A completed stage gets its device, actual input and timestamps from `status --json --all`, and its key metrics from that stage's `metrics.json`. A pending stage shows the resolved input from `stages --json --all`. `05a` is drawn as a side branch. Stages omitted by selection remain visible and labeled “skipped”; they do not count toward progress.

## CLI parity

| Page field or action | CLI source or command |
| --- | --- |
| Stage order and selection | `nanopipe stages --profile P --json --all`: `stages[]`, `order`, `selected` |
| Pipeline or STAGES label | `nanopipe stages --profile P --json --all`: `selection.mode`, `selection.value` |
| Circle number, name and side branch | `nanopipe stages --profile P --json --all`: `stages[].number`, `name` |
| Description | `nanopipe stages --profile P --json --all`: `stages[].description` |
| Implementation and checkpoint eligibility | `nanopipe stages --profile P --json --all`: `stages[].impl`, `file`, `kind` |
| Resolved input before a run | `nanopipe stages --profile P --json --all`: `stages[].input` |
| Profile and run home | `nanopipe status --profile P --json --all`: `profile`, `home` |
| Circle state and completed count | `nanopipe status --profile P --json --all`: `stages[].state`, `selected` |
| Current stage and elapsed time | `nanopipe status --profile P --json --all`: `stages[].state`, `wall_s`, `selected` |
| Started, finished, wall time | `nanopipe status --profile P --json --all`: `stages[].started`, `finished`, `wall_s` |
| Device and actual input | `nanopipe status --profile P --json --all`: `stages[].device`, `input` |
| Key metrics | `metrics.json` in the directory from `nanopipe status --profile P --json --all`: `stages[].run_dir` |
| Run directory for checkpoint evaluation | `nanopipe status --profile P --json --all`: `stages[].run_dir` |
| Select a circle / inspect details | `nanopipe stages --profile P --json --all` and `nanopipe status --profile P --json --all` |
| Refresh every two seconds | `nanopipe stages --profile P --json --all` and `nanopipe status --profile P --json --all` |
| Run a selected stage (shown for copying) | `STAGES=... NANOPIPE_HOME=... nanopipe run NAME --profile P` |
| Show stage status (shown for copying) | `STAGES=... NANOPIPE_HOME=... nanopipe status --profile P --json --all` |
| Evaluate a checkpoint (shown for copying) | `STAGES=... NANOPIPE_HOME=... nanopipe eval RUN_DIR --profile P --json` |
| Start and stop UI | `nanopipe ui --profile P --port N`; `nanopipe ui --stop` |
| Circle state colour, icon and text | `nanopipe status --profile P --json --all`: `stages[].state` (pending, running, paused, stopped, done, failed, skipped, refused) |
| Running stage progress bar | `nanopipe status --profile P --json --all`: `stages[].progress.step`, `progress.total` (drawn in the common bar under the chain, not on the circle) |
| Per-stage ETA on each circle | `nanopipe eta --profile P --json`: `stages[].likely_s`, `basis` (also `status --json --all`: `eta`) |
| Header finish: likely and at latest | `nanopipe eta --profile P --json`: `likely`, `latest`, `unknown` |
| State meaning | `nanopipe status STAGE --profile P --json`: `stages[].note` |
| Algorithm note | `nanopipe status STAGE --profile P --json`: `stages[].algorithm`; `nanopipe stages --profile P --json --all`: `stages[].note` |
| Step, loss, rate and stage ETA line | `nanopipe status STAGE --profile P --json`: `stages[].progress` (`step`, `total`, `loss`, `rate`, `eta_s`) and `eta.stages[]` |
| Active stage ring (running blinks, paused steady) | `nanopipe status --profile P --json --all`: `stages[].state` |
| Common bar: overall percent (derived) | `nanopipe status --profile P --json --all`: `stages[].wall_s` of the done stages and the running one; `eta.remaining_s.likely` (also `nanopipe eta --profile P --json`); unknown when `eta.unknown` is not empty |
| Common bar: active stage percent and step | `nanopipe status --profile P --json --all`: `stages[].progress.step`, `progress.total` of the running (else paused) stage |
| Common bar: finish likely and at latest | `nanopipe eta --profile P --json`: `likely`, `latest` (also `status --json --all`: `eta`) |
| Stage full name and explanation | `nanopipe stages --profile P --json --all`: `stages[].full_name`, `explain` (from `stages/stages.yaml`) |
| Input folder and its files | `nanopipe files NAME --profile P --json`: `input.spec`, `input.path`, `input.local`, `input.exists`, `input.files[]` (`path`, `size`, `modified`), `input.more` |
| Output folder (run directory) and its files | `nanopipe files NAME --profile P --json`: `output.path`, `output.exists`, `output.files[]`, `output.more` |
| Folder and file view links (derived) | the bridge adds `input.view` and `output.view` to `nanopipe files NAME --json`; each file link is that view plus `files[].path`. Only folders inside the run home or the repository's `data` folder get a view |
| Open folder button (input or output) | `nanopipe open NAME --input --profile P --json` or `--output` |
| Pause button (running stage) | `nanopipe pause NAME --profile P --json` |
| Resume button (paused, stopped or failed stage) | `nanopipe resume NAME --profile P --json` |
| Rerun from start button (a stage that is not resumable) | `nanopipe resume NAME --restart --profile P --json` |
| Stop button (running stage) | `nanopipe stop NAME --profile P --json` |
| Header: run time (sum of stage walls) | `nanopipe status --profile P --json --all`: the sum of `stages[].wall_s` of the selected stages |
| Header: finished (an ended run) | `nanopipe status --profile P --json --all`: every selected `stages[].state` done, failed or stopped; the latest `stages[].finished` |

Pause, resume, stop and Open folder post to the page's bridge, which runs exactly the CLI verb shown in each button's tooltip and shows its `message`; there is no UI-only action. Starting a stage, `stop --now`, `start --chain`, `resume --chain` and `logs` are CLI only. Apart from those three buttons the page is read only. Copying a displayed command uses the browser's usual text selection. Evaluation is offered only for checkpoint stages. A skipped stage's run command selects that stage alone; prerequisite and `INIT_FROM` rules still apply.

The colour theme button in the header (Auto, then Light, then Dark) is a view preference kept in the browser (`localStorage` key `nanopipe-theme`). It is not a pipeline action, so it has no CLI path. Auto follows the system's light or dark setting. Circles carry no progress bar. The running stage's circle has a blinking outer ring and a paused one a steady ring (no animation when the system asks for reduced motion); only the running circle shows its ETA text. One common bar under the chain, shown while a stage is running or paused, reads for example `Overall 60% · pretrain (Pretraining) 25% (step 2 of 8) · done ≈ 14:20, at latest 15:05`. The overall percent is time-weighted: the done stages' `wall_s` plus the running stage's elapsed `wall_s`, over that plus `eta.remaining_s.likely`. A paused stage's time is not counted as done. When any selected stage has no estimate the bar says `Overall unknown (no estimate for …)` and shows the stage percent only. The estimates for pending stages are in the header's finish line and in a selected stage's details (`nanopipe eta --profile P --json`).

A stage with a `full_name` in `stages/stages.yaml` shows it beside its short name in the details heading, the circle's tooltip and its accessible label; its `explain` text is in a collapsed "What is NAME?" block in the details panel. Both are for people reading the console and come from `nanopipe stages --json --all`; the plain `stages --json` table is unchanged.

The details panel lists the selected stage's input folder (resolved the way `nanopipe run` resolves it) and its run directory, each with up to eight files and a count of the rest, from `nanopipe files NAME --json`. Folder and file links open a read-only view in a new tab, served by the page's own loopback bridge (`view/home/…` for the run home, `view/data/…` for the repository's `data` folder): a folder listing, a UTF-8 text file inline (the first 256 KiB, with a truncated note) or any other file as a download. The bridge answers GET only for views, resolves real paths and refuses '..', absolute paths, links that leave the root and requests for another host with 403. An `hf:` input and a stage with no input show as text. Open folder runs `nanopipe open`, which uses the OS file manager (`open`, `explorer`, `xdg-open`) or the command in `NANOPIPE_OPENER`.

The header's run time is the sum of the selected stages' `wall_s`; restored sessions and the gaps between them are not counted. When every selected stage is done, failed or stopped the run has ended: the header says `Finished HH:MM` (the latest stage end) and never a likely or latest finish.

## Cloud run

`tools/cloud/pass1.bsh watch RUN_ID [--port N]` shows a cloud run in this same page. Run it under the operator's own credentials, for example `bashy secret exec AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY -- tools/cloud/pass1.bsh watch RUN_ID` with `PASS1_S3_PREFIX` set, and open the printed loopback URL (default port 8767). Every half heartbeat (`PASS1_BEAT_S`, 60 s by default) the watch process reads `runs/RUN_ID/status.json` into a local view folder (`PASS1_VIEW_DIR`, default `.nanopipe/cloud/RUN_ID/view`). A failed read keeps the last good copy, so that copy ages into stale. The bridge (`stages/ui.bsh cloud`) is started without any `AWS_*` variable and makes no AWS call; it binds to 127.0.0.1, answers `api/state` for loopback hosts only and ends with the watch process (Ctrl-C). The page is read only in this mode: it has no buttons, and it shows the `pass1.bsh status`, `logs` and `stop` commands for copying. Python lives in `src/nanopipe/cloudview.py`, which turns `status.json` into the page's usual payload plus `cloud`.

The circles are the job's steps (`status.json .steps`, which the job declares with `job_steps` and reports with `job_step`) or, for the chain, its planned stages (`.plan`, with the results in `.stages`). The active step has the ring. The common bar shows the run percent (the time since launch over that plus the run's likely remaining time) and the active step's percent. That percent comes from the newest progress report, and only when the report belongs to that step: the same stage, and not older than the step's start. The header shows the run id, the state, `updated N s ago`, the spend against the stop with its projection, and the finish: likely and at latest, with its basis. A status older than two heartbeats (`.beat_s`), or no status at all, is stale. The header then says `STALE` with the status's age, the last-running circle shows `? unknown` without a ring, and no bar, progress or ETA is shown. An ended run (state done, failed or stopped) shows `Finished` and no ETA.

| Page field (cloud run) | CLI source |
| --- | --- |
| Cloud: circles (job steps) | `pass1.bsh status RUN_ID --json`: `steps[]` (`name`, `state`, `wall_s`) |
| Cloud: circles (chain stages) | `pass1.bsh status RUN_ID --json`: `plan`, `stages[]` (`name`, `kind`, `rc`, `result`), `stage`, `state` |
| Cloud: active step percent | `pass1.bsh status RUN_ID --json`: `progress` (`stage`, `step`, `total`, `time`) |
| Cloud: run percent | `pass1.bsh status RUN_ID --json`: `spend.elapsed_s`, `eta.remaining_s.likely` |
| Cloud: finish likely, at latest, basis | `pass1.bsh status RUN_ID --json`: `eta.likely`, `eta.latest`, `eta.basis` |
| Cloud: spend against the stop | `pass1.bsh status RUN_ID --json`: `spend.spent_usd`, `spend.projected_usd`, `spend.stop_usd` |
| Cloud: run id, state and age | `pass1.bsh status RUN_ID --json`: `run_id`, `state`, `reason`, `updated`, `beat_s` |
| Cloud: start the view | `pass1.bsh watch RUN_ID --port N` |

