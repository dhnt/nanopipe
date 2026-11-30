# Pipeline console contract

## How assertions are judged

Each assertion uses a fresh temporary `NANOPIPE_HOME`, `PIPELINE=minimal`, the tiny CPU profile and the public `nanopipe` command on `PATH`. `ui-probe` is an observation adapter. It reads `stages --json --all` and `status --json --all`, renders the page's inline JavaScript in a small DOM harness, and reports only stable structural facts. It does not train a model. No network, GPU or external CDN is used. The three JSON observations are closed. `IMPL` points to the candidate repository for the HTML, parity table and DOM harness. The observer is not a second implementation of the page.

A stage circle is a focusable button whose accessible label contains its number, name and text state. The selection contains data, tokenizer and pretrain. Omitted stages have state `skipped`; stage 05a is a side branch. The details panel carries status, started, finished, wall time, device, implementation, input and key metrics, with the run, status and checkpoint evaluation commands shown as text. [docs/ui.md](../../docs/ui.md) lists each field and action and its CLI path.

### UI-01
The page renders the full inventory, with exactly one circle for each selected stage and a labeled skipped state for every omitted stage. The selected checkpoint's details fields and commands are present.
```console
$ ui-probe inventory --json
{"buttons":13,"clicked":true,"commands":["eval","run","status"],"fields":["Device","Finished","Implementation","Input read","Run status","Started","Wall time"],"labels":true,"selected":3,"side":"stage side","skipped":10}
```
exit: 0

### UI-02
CLI status supports the live run states and selection state.
```console
$ ui-probe states --json
{"skipped":10,"started":true,"states":["running","failed","refused"]}
```
exit: 0

### UI-03
All page fields and actions are represented by the parity table and backed by CLI keys.
```console
$ ui-probe parity --json
{"actions":6,"fields":13,"home":true,"selection":true,"stage_keys":true,"status_keys":true,"table":true}
```
exit: 0

## Live states, notes, ETA and controls (UI-04, UI-05)

`ui-probe live` writes run records as the runner does (data running with a loop report at step 3 of 8, tokenizer paused, pretrain stopped), reads `stages --json --all` and `status --json --all` (which carries the chain `eta`), and renders the page with the selected stage pretrain. `ui-probe control-parity` reads `status pretrain --json`, `eta --json`, the parity table and the page bridge. Each circle shows its state by colour (`data-state`), icon and text; a running stage shows a progress bar and its ETA; the details panel shows the state's meaning and the algorithm note; the header shows the likely and latest finish, or that it is unknown; the pause, resume and stop buttons run the CLI verbs named in their tooltips.

### UI-04
The page shows running, paused and stopped stages by colour, icon and text, a progress bar and ETA on the running circle, the state note and algorithm of the selected stage, its resume control as the CLI verb, and an honest unknown finish when some stage has no estimate.
```console
$ ui-probe live --json
{"algorithm":true,"basis":["measured","unknown","unknown"],"circles":["▶ running","⏸ paused","■ stopped"],"colours":["running","paused","stopped"],"controls":["nanopipe resume pretrain --profile tiny --json"],"eta":true,"finish":"finish unknown (no estimate for tokenizer, pretrain)","note":true,"progress":[3,8]}
```
exit: 0

### UI-05
Every new page field and action is in the parity table with its CLI path, the CLI JSON has the keys the page reads, and the page bridge runs the CLI verb itself.
```console
$ ui-probe control-parity --json
{"actions":4,"bridge":true,"cli_verbs":true,"eta_keys":true,"fields":7,"status_keys":true,"table":true}
```
exit: 0

## View: title, colour theme and the active stage (UI-06 to UI-08)

These come from owner shaping on 2026-11-30, made while viewing the console. `ui-probe title` reads the page's title and heading. `ui-probe theme` checks three things:
- the light theme, the chosen dark theme and the system-following dark theme define the same colour set, covering every colour the page uses;
- the header toggle cycles Auto, then Light, then Dark;
- a stored choice applies when the page loads.

The probe runs the page's own theme script in a small harness to check the last two. `ui-probe active` renders a running, a paused and a pending stage, each with an estimate. The theme is a view preference, not a pipeline action, so it has no CLI path; docs/ui.md says so.

### UI-06
The page title and its heading are both "Nanopipe".
```console
$ ui-probe title --json
{"heading":"Nanopipe","title":"Nanopipe"}
```
exit: 0

### UI-07
The page follows the system's light or dark setting by default. A header toggle cycles Auto, Light and Dark, and the choice is remembered in the browser. Both themes define every colour the page uses.
```console
$ ui-probe theme --json
{"cycle":["auto","light","dark","auto"],"follows_system":true,"remembered":"dark","same_colours":true}
```
exit: 0

### UI-08
A circle shows a progress bar only for the active stage (running or paused) and an ETA only for the running stage. A pending stage's estimate stays in the header's finish line and in its details.
```console
$ ui-probe active --json
{"data":{"bar":true,"eta":true},"pretrain":{"bar":false,"eta":false},"tokenizer":{"bar":true,"eta":false}}
```
exit: 0

### UI-09
A hidden element is never drawn. The page hides the progress bar on every stage that is not active, but a style rule that displays progress bars must not bring the hidden bars back as empty, animated tracks. Owner report, 2026-11-30: "the progress bar … is shown for every stage". `ui-probe hidden` reads the stylesheet. The DOM harness does not compute styles, so UI-08 alone could not see this.
```console
$ ui-probe hidden --json
{"hidden_rule":true,"progress_display_rules":1}
```
exit: 0
