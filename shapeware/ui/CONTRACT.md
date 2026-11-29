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
