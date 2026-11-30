# Pipeline console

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
| Running stage progress bar | `nanopipe status --profile P --json --all`: `stages[].progress.step`, `progress.total` |
| Per-stage ETA on each circle | `nanopipe eta --profile P --json`: `stages[].likely_s`, `basis` (also `status --json --all`: `eta`) |
| Header finish: likely and at latest | `nanopipe eta --profile P --json`: `likely`, `latest`, `unknown` |
| State meaning | `nanopipe status STAGE --profile P --json`: `stages[].note` |
| Algorithm note | `nanopipe status STAGE --profile P --json`: `stages[].algorithm`; `nanopipe stages --profile P --json --all`: `stages[].note` |
| Step, loss, rate and stage ETA line | `nanopipe status STAGE --profile P --json`: `stages[].progress` (`step`, `total`, `loss`, `rate`, `eta_s`) and `eta.stages[]` |
| Pause button (running stage) | `nanopipe pause NAME --profile P --json` |
| Resume button (paused, stopped or failed stage) | `nanopipe resume NAME --profile P --json` |
| Rerun from start button (a stage that is not resumable) | `nanopipe resume NAME --restart --profile P --json` |
| Stop button (running stage) | `nanopipe stop NAME --profile P --json` |

Pause, resume and stop post to the page's bridge, which runs exactly the CLI verb shown in each button's tooltip and shows its `message`; there is no UI-only action. Starting a stage, `stop --now`, `start --chain`, `resume --chain` and `logs` are CLI only. Apart from those three buttons the page is read only. Copying a displayed command uses the browser's usual text selection. Evaluation is offered only for checkpoint stages. A skipped stage's run command selects that stage alone; prerequisite and `INIT_FROM` rules still apply.

The colour theme button in the header (Auto, then Light, then Dark) is a view preference kept in the browser (`localStorage` key `nanopipe-theme`). It is not a pipeline action, so it has no CLI path. Auto follows the system's light or dark setting. Circles carry a progress bar only for the active stage (running or paused) and an ETA only for the running one. The estimates for pending stages are in the header's finish line and in a selected stage's details (`nanopipe eta --profile P --json`).
