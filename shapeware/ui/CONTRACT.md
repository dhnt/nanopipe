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

### UI-09
A hidden element is never drawn. The page hides the progress bar on every stage that is not active, but a style rule that displays progress bars must not bring the hidden bars back as empty, animated tracks. Owner report, 2026-11-30: "the progress bar … is shown for every stage". `ui-probe hidden` reads the stylesheet. The DOM harness does not compute styles, so UI-08 alone could not see this.
```console
$ ui-probe hidden --json
{"hidden_rule":true,"progress_display_rules":1}
```
exit: 0

## Active ring, one common bar and the stage glossary (UI-10 to UI-13)

These come from owner shaping on 2026-11-30, made while viewing the console, and they are for humans: they make the pipeline easier to understand and easier to navigate (agents use the CLI). Owner: "instead of the current swinging bar -- change it to: blinking outer circle on the active stage (circle with number) and a common bar with real eta, i.e percentage of overall progress and the percentage of the stage", and "add the full spelling for acronyms e.g. sft/dpo/rlvr and a brief short explanation <expandable block>".

Circles carry no progress bar any more. This supersedes the per-circle bar that UI-04 (`progress`) and UI-08 (`bar`) observe; their text is left as it was, and features.yaml records the supersession. `ui-probe ring` reads the stylesheet for the ring each state gets (the DOM harness does not compute styles) and renders a running, a paused and a pending stage. `ui-probe overall` and `ui-probe overall-unknown` render the minimal chain with CLI-shaped status rows and `eta`. The overall percent is time-weighted: the done stages' `wall_s` plus the running stage's `wall_s` (its elapsed time in `status --json --all`), divided by that plus `eta.remaining_s.likely`. The finish part of the line must match the header's finish. `ui-probe glossary` reads `stages --json --all`, whose rows carry `full_name` and `explain` from stages/stages.yaml, and renders the page with pretrain selected.

### UI-10
No circle has a progress bar. The running stage's circle has a blinking outer ring, a paused stage a steady ring, and other stages none; with reduced motion the ring does not animate. The text state stays.
```console
$ ui-probe ring --json
{"circle_bars":0,"circle_text":["▶ running","⏸ paused","○ pending"],"reduced_motion":true,"ring":{"paused":"steady","pending":"none","running":"blink"}}
```
exit: 0

### UI-11
One common bar under the chain shows the overall percent, the active stage's name and percent with its step, and the run's likely and latest finish. A paused stage's time does not count as done. The bar is hidden when nothing is running or paused.
```console
$ ui-probe overall --json
{"idle":{"hidden":true},"paused":{"bar":[55,100],"eta":true,"label":"Overall progress","line":"Overall 55% · pretrain (Pretraining) paused at 25% (step 2 of 8)"},"running":{"bar":[60,100],"eta":true,"label":"Overall progress","line":"Overall 60% · pretrain (Pretraining) 25% (step 2 of 8)"}}
```
exit: 0

### UI-12
When any selected stage has no estimate, the common bar says the overall progress is unknown and why, and shows the stage percent only.
```console
$ ui-probe overall-unknown --json
{"bar":[25,100],"eta":true,"label":"tokenizer progress (overall unknown)","line":"Overall unknown (no estimate for pretrain) · tokenizer 25% (step 2 of 8)"}
```
exit: 0

### UI-13
A stage with a full name shows it beside its short name in the details heading, the circle's tooltip and its accessible label. The details panel has a collapsed "What is NAME?" block with the stage's plain explanation. The text comes from `stages --json --all`.
```console
$ ui-probe glossary --json
{"cli":true,"collapsed":true,"explained":true,"heading":"03 · pretrain · Pretraining","label":"06 sft (Supervised fine-tuning): skipped by selection","summary":"What is pretrain?","titles":{"dpo":"dpo · Direct preference optimization","rlvr":"rlvr · Reinforcement learning from verifiable rewards","sft":"sft · Supervised fine-tuning"}}
```
exit: 0

### UI-14
Restates the parts of the retired UI-04 that still hold under P7. Each circle shows its state by colour, icon and text, and the running circle shows its ETA. The details panel shows the state note and the algorithm of the selected stage, plus its resume control as the CLI verb. The header gives an honest unknown finish when a stage has no estimate.
```console
$ ui-probe live-core --json
{"algorithm":true,"basis":["measured","unknown","unknown"],"circles":["▶ running","⏸ paused","■ stopped"],"colours":["running","paused","stopped"],"controls":["nanopipe resume pretrain --profile tiny --json"],"eta":true,"finish":"finish unknown (no estimate for tokenizer, pretrain)","note":true}
```
exit: 0

## Input and output folders (UI-15, UI-16)

This comes from owner shaping on 2026-11-30, made while viewing the console, and is for humans: it makes the pipeline easier to navigate. Owner: "pipeline ui enhancement: add links to the input/output folder/files so one could view/open". The CLI comes first: `nanopipe files STAGE --json` lists the stage's input folder (as the runner resolves it) and its run directory, and `nanopipe open STAGE --input|--output` shows one in the file manager (pipeline P-49 to P-54).

`ui-probe files` and `ui-probe views` write the fixture into the temporary home, add a 300 KiB text file to pretrain's run directory and a link `escape` from the home to a folder outside it, and start the page's own bridge (`stages/ui.bsh serve`) on a free loopback port, with `NANOPIPE_OPENER` set to a recorder so no window opens. `files` reads `api/files?stage=pretrain` from the bridge, renders the page with pretrain selected and requests every link the page shows. `views` requests the bridge's read-only views directly. The bridge serves views from the run home and the repository's `data` folder only.

### UI-15
The details panel shows the selected stage's input and output folders as links that open in a new tab, a short list of their files with each file a link, and an Open folder button per folder whose tooltip is the CLI verb. Every link is served.
```console
$ ui-probe files --json
{"input":{"files":["tokenizer.pkl"],"folder":"view/home/tokenizer/tiny/","open":"nanopipe open pretrain --input --profile tiny --json"},"links_served":true,"new_tab":true,"output":{"files":["DONE","ckpt/meta_000000.json","ckpt/model_000000.pt","notes.txt"],"folder":"view/home/runs/tiny/03-pretrain/","open":"nanopipe open pretrain --output --profile tiny --json"}}
```
exit: 0

### UI-16
The bridge's views are read only and stay inside their roots: a folder listing, a text file inline and capped at 256 KiB with a truncated note, any other file as a download. A path with '..' (also percent-encoded), an absolute path, a link that leaves the root, an unknown root and a request for another host are refused with 403; other methods are not served. Open folder runs `nanopipe open` through the bridge.
```console
$ ui-probe views --json
{"absolute":403,"dotdot":403,"download":"attachment","encoded_dotdot":403,"listing":200,"missing":404,"open":{"exit":0,"opened":true},"other_host":403,"post":404,"put":501,"symlink":403,"text":200,"truncated":true,"unknown_root":403}
```
exit: 0

## A cloud run in the console, and an ended run's header (UI-17 to UI-19)

This comes from owner shaping on 2026-11-30 (S758 P10) and is for humans. The owner wants to watch a cloud run in the console used locally, and never to see wrong progress. `tools/cloud/pass1.bsh watch RUN_ID` fetches the run's `status.json` with the operator's credentials, and the page's bridge (`stages/ui.bsh cloud`) draws it with `nanopipe.cloudview`; the CLI path is `pass1.bsh status RUN_ID --json`. The owner also saw a finished run's header print "Finish likely <now>, at latest <now>". `ui-probe cloud` and `ui-probe cloud-stale` draw a job run's `status.json` fixture as fresh (30 s old) and as stale (121 s old, over two 60 s heartbeats). `ui-probe ended` draws the minimal ladder with every selected stage done.

### UI-17
A cloud job run's steps are circles with the running one active; the common bar shows the run percent, the active step's percent and step, and the finish with its basis; the header shows the update age and the spend against the stop with its projection. The page has no buttons in this mode, and the bridge holds no AWS access.
```console
$ ui-probe cloud --json
{"basis": true, "circles": ["✓ done", "✓ done", "▶ running", "○ pending"], "controls": 0, "no_aws_in_bridge": true, "overall": "Overall 75%", "spend": "spent USD 0.95 of the USD 40.00 stop, projected USD 1.26 at the likely finish, USD 1.42 at the latest", "step": "j3-jepa-l1 sft (Supervised fine-tuning) 25% (step 30 of 120)", "updated": "updated 30 s ago"}
```
exit: 0

### UI-18
A status older than two heartbeats is shown as stale with its age: no bar, no progress, no ETA, and the last-running circle as unknown. A missing status is stale too.
```console
$ ui-probe cloud-stale --json
{"active": "? unknown", "age": "STALE: the status is 2 min 1 s old", "bar_hidden": true, "eta": null, "finish": "finish unknown (no fresh status)", "missing": "Cloud run pass1-ab · STALE: no status yet", "progress": 0}
```
exit: 0

### UI-19
When every selected stage has ended, the header says when the run finished and never a likely or latest finish; its run time is the sum of the stage walls, labelled so.
```console
$ ui-probe ended --json
{"finished": true, "likely_or_latest": false, "run_time": "run time 1 h 30 min (sum of stage walls)"}
```
exit: 0

## Retired assertions

Retired assertions are kept word for word as blockquotes, so the runner does not execute them. Each comes with the SHA-256 of its original text (the heading line through `exit:`, with a trailing newline), the assertion that supersedes it, and the ruling.

This is the hand format, used until the generic shapeware supersede mechanism lands (umbrella todo f8690202). That mechanism will adopt these records.

### Resolution: UI-08 superseded by UI-10 and UI-11
- **Superseded:** UI-08 (whole).
- **By:** UI-10 (no per-circle bars; a ring on the active stage) and UI-11 (one common bar).
- **Ruling (owner, 2026-11-30):** "instead of the current swinging bar -- change it to: blinking outer circle on the active stage (circle with number) and a common bar with real eta, i.e percentage of overall progress and the percetage of the stage". Resolution approved: "yes resolve by hand".
- **Original sha256:** b565df19e6f751b2f6964f6fb7b84c877694ed4d11704d1d11e00cbcd757a071

> ### UI-08
> A circle shows a progress bar only for the active stage (running or paused) and an ETA only for the running stage. A pending stage's estimate stays in the header's finish line and in its details.
> ```console
> $ ui-probe active --json
> {"data":{"bar":true,"eta":true},"pretrain":{"bar":false,"eta":false},"tokenizer":{"bar":true,"eta":false}}
> ```
> exit: 0

### Resolution: UI-04 superseded in part by UI-10, restated as UI-14
- **Superseded:** UI-04, its `progress` field only: a bar on the running circle.
- **By:** UI-10.
- **Still valid:** every other field, restated word for word in UI-14, so no coverage is lost.
- **Ruling:** as for UI-08 above.
- **Original sha256:** 297956095ec0f9e854123c37ad65caa776c78829326d6617334555c591ec6284

> ### UI-04
> The page shows running, paused and stopped stages by colour, icon and text, a progress bar and ETA on the running circle, the state note and algorithm of the selected stage, its resume control as the CLI verb, and an honest unknown finish when some stage has no estimate.
> ```console
> $ ui-probe live --json
> {"algorithm":true,"basis":["measured","unknown","unknown"],"circles":["▶ running","⏸ paused","■ stopped"],"colours":["running","paused","stopped"],"controls":["nanopipe resume pretrain --profile tiny --json"],"eta":true,"finish":"finish unknown (no estimate for tokenizer, pretrain)","note":true,"progress":[3,8]}
> ```
> exit: 0
