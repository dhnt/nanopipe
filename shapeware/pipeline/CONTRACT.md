# nanopipe pipeline contract (`CONTRACT.md`)

Behavioural specification for the `pipeline` surface of nanopipe: the `nanopipe` command line (`stages`, `status`, `fixture`, `run`, `source`) and the dag chain that orders the stages. The reference is the nanopipe repository at commit `6b2405b2a6b9bf1bf130dd8091427a24e4c44ae0`. The assertions check structure (exit codes, refusals, the stage table, files written, the `metrics.json` key set, the order rules), never model quality. Each stage's own behaviour is specified by that stage's surface; `eval`, `chat`, `serve` and `stop` belong to the `eval` and `release` surfaces.

## How assertions are judged

- **State model.** The assertions run in order against one data folder. A run starts with `NANOPIPE_HOME` set to an absolute path that does not exist yet, and the judge removes that folder before every run. P-01 to P-13 see an empty home, P-14 creates the fixture, P-16 seeds the chain, and P-18 to P-27 build on the runs before them.
- **Venue.** The working directory is a scratch folder that holds a copy of `examples/`. `nanopipe` is on `PATH`. `IMPL` is the absolute path of the implementation checkout (the folder that holds `dag.md`). `HOME` and `TMPDIR` are throwaway folders. The tools `sh`, `ls`, `grep`, `jq` and `bashy` are on `PATH`; `ls`, `grep` and `jq` only read what an earlier step wrote.
- **Profile.** Every assertion uses the `tiny` profile on the CPU. No assertion needs a GPU, the network or a download.
- **Comparison.** A command that carries `--json` and has a JSON block is compared structurally, in any key order. `"..."` as a value matches any value, and `"...": "..."` allows additional keys; an object without that marker is closed. The stage table (P-02) and the status object (P-04 form, P-26) are closed, because a reader iterates over them and an extra or missing stage changes the chain. Every other block is compared as text against standard output followed by standard error; `...` matches any text, including none. An assertion with an empty block checks the exit code only.
- **Open values.** `started`, `finished`, `wall_s`, `torch`, `input` and everything under `metrics` are open values: the contract fixes which keys exist, not what the numbers are.

## Output rules

- **Streams.** A result goes to standard output. A stage run may also print progress on either stream; the contract never fixes that text.
- **Errors.** A refusal or a usage error prints one line starting with `nanopipe: ` on standard error (argument errors from the option parser print a usage line first), prints nothing on standard output, and exits 2. Exit 0 means the command did what it says.
- **`--json`** (on `stages` and `status`) prints exactly one JSON object on one line.
- **`--profile NAME`** (on `status`, `fixture`, `run`) selects `profiles/NAME.env` in the implementation. It is required on `fixture` and `run` and defaults to `tiny` on `status`. A name with no such file is refused with `nanopipe: unknown profile: NAME` (P-05, P-08).
- **`--seed N`** (on `run`) is an integer that replaces the profile's `SEED` for that run and is recorded in `metrics.json` (P-18, P-22).

## Definitions (input)

- **Home.** `NANOPIPE_HOME` is the root of everything a run writes: `data/<profile>/` (parquet shards and `manifest.json`), `tokenizer/<profile>/tokenizer.pkl`, and `runs/<profile>/<NN>-<stage>/` for each stage. Give it as an absolute path (see the known issue on the default).
- **Stage table.** The effective chain is selected from the registry by `PIPELINE` (default `full`) or an ordered `STAGES` override. The JSON object names that choice in `selection.mode` and `selection.value`. The default full chain has thirteen stages, including side stage `05a trajectories`; `eval` may be added to any rung. Each entry reports its registered file, implementation, kind, description, name, number, order and resolved input. P-02 is the whole default table.
- **Stage name.** `run STAGE` accepts a registered stage name. Any other name is refused with `nanopipe: unknown stage: NAME`. Boundary pair: `nope` is refused (P-07); `pretrain` is accepted (P-18).
- **Profile file.** `KEY=value` lines; blank lines and lines starting with `#` are ignored. The keys `DEPTH`, `SEQ_LEN`, `TOKENS`, `STEPS`, `BATCH_SIZE`, `SEED` and `DEVICE` are required, and `DEVICE` is one of `auto`, `cpu`, `cuda`. The reference's `tiny` profile has `SEED=42` and `DEVICE=cpu`.
- **Run directory.** A successful run of stage NN-name leaves `runs/<profile>/<NN>-<name>/` holding `metrics.json`, `log.txt` and `DONE`, plus `ckpt/` with `model_000000.pt` and `meta_000000.json` for the checkpoint stages (03 to 12). `DONE` holds the line `ok` and is written last; a run that fails or is refused leaves no `DONE` of its own.
- **metrics.json.** One JSON object with exactly these eleven keys: `stage`, `profile`, `seed`, `input`, `started`, `finished`, `wall_s`, `device`, `torch`, `peak_mem_bytes`, `metrics`. `metrics` is an object of stage-specific values, specified by each stage's surface.
- **Stage trace.** Every stage run appends JSON lines to `trace/<profile>/<NN>-<stage>/trace.jsonl` under the home, beside (not in) its run directory, and the file survives reruns: `start` when it begins, `progress` from its training or generation loop, then `end` with `wall_s`, or `fail` with the error. A refusal by the command line is recorded as one `fail` with `"source":"pipeline"`. `progress.json` in the same folder holds the loop's latest report (`stage`, `step`, `total`, `loss`, `steps_per_s`, `eta_s`). The text of the progress lines on standard error is open (P-36 to P-38).
- **Fixture.** `fixture --profile tiny` writes tiny data shards with a manifest, a tokenizer, and for every stage a run directory with `DONE` (holding `fixture`) and, for stages 03 to 12, a random-initialised checkpoint. It exists so that one stage can be run without the stages before it. Only the profile `tiny` is allowed: boundary pair `smoke` refused (P-06), `tiny` accepted (P-14).
- **Seeding a real chain.** [`examples/seed-tiny.sh`](examples/seed-tiny.sh) runs the fixture and then removes `runs/`, which keeps the data and tokenizer inputs and nothing else, so each stage must produce its own output (P-16).

## Order rules

- **Checkpoint stages.** A stage whose `input_stage` is set refuses to run unless that stage's run directory holds `DONE`: `nanopipe: <stage>: missing input DONE: <path>`, exit 2. Boundary pair: `midtrain` is refused while `03-pretrain/DONE` is missing (P-11) and runs once `pretrain` has succeeded (P-25).
- **pretrain** has no input stage; it needs `tokenizer/<profile>/tokenizer.pkl` and `data/<profile>/manifest.json` and otherwise refuses with `nanopipe: pretrain: missing tokenizer or data input` (P-10).
- **tokenizer** needs the data manifest; **data** on `tiny` creates its seed input on an empty home (P-09, P-12).
- **eval** takes the last checkpoint when selected.
- **A refusal changes no status**: after P-05 to P-12 only the successful `data` run is DONE (P-13).
- **The dag chain.** `dag.md` in the implementation root has a `chain` target that runs the effective selection, plus `source` and one target per stage. The individual targets retain their declared requirements (P-27); `bashy dag tokenizer` runs data first (P-17).

## Not asserted here

- An environment variable overrides a profile key of the same name, and any key starting with a stage prefix (`DATA_`, `TOKENIZER_`, `PRETRAIN_`, `MIDTRAIN_`, `LONGCTX_`, `TRAJ_`, `SFT_`, `RM_`, `DPO_`, `RLVR_`, `AGENT_RL_`, `DISTILL_`, `RELEASE_`, `EVAL_`, `MODEL_`). The judge runs with none of them set. No assertion exercises the override; it is an open question in `SKILL.md`.
- `nanopipe source` fetching over the network (P-03 only checks an already fetched pin).

### P-01
List the thirteen stages of the default full selection as text, including side stage 05a, one `NN name` line each, in pipeline order.
```console
$ nanopipe stages
01 data
02 tokenizer
03 pretrain
04 midtrain
05 longctx
05a trajectories
06 sft
07 rm
08 dpo
09 rlvr
10 agent-rl
11 distill
12 release
```
exit: 0

### P-02
The effective full chain as one closed JSON object: registered file, implementation, name, number, order and resolved input for every selected stage.
```console
$ nanopipe stages --json
{"selection":{"mode":"pipeline","value":"full"},"stages":[{"description":"Prepare and inspect the training corpus for this profile.","file":"01-data.bsh","impl":"default","input":null,"kind":"data","name":"data","number":"01","order":1},{"description":"Build the tokenizer used by later stages.","file":"02-tokenizer.bsh","impl":"default","input":"data","kind":"tokenizer","name":"tokenizer","number":"02","order":2},{"description":"Train the base model on the prepared corpus.","file":"03-pretrain.bsh","impl":"default","input":"tokenizer","kind":"checkpoint","name":"pretrain","number":"03","order":3},{"description":"Continue base training with the midtraining schedule.","file":"04-midtrain.bsh","impl":"default","input":"pretrain","kind":"checkpoint","name":"midtrain","number":"04","order":4},{"description":"Extend the checkpoint for longer context windows.","file":"05-longctx.bsh","impl":"default","input":"midtrain","kind":"checkpoint","name":"longctx","number":"05","order":5},{"description":"Generate teacher trajectories for supervised training.","file":"05a-trajectories.bsh","impl":"default","input":null,"kind":"side","name":"trajectories","number":"05a","order":6},{"description":"Teach the checkpoint to follow examples and dialogue.","file":"06-sft.bsh","impl":"default","input":"longctx","kind":"checkpoint","name":"sft","number":"06","order":7},{"description":"Train a reward model from ranked response pairs.","file":"07-rm.bsh","impl":"default","input":"sft","kind":"checkpoint","name":"rm","number":"07","order":8},{"description":"Align the model with preference pairs using DPO.","file":"08-dpo.bsh","impl":"default","input":"rm","kind":"checkpoint","name":"dpo","number":"08","order":9},{"description":"Improve verifiable reasoning with reinforcement learning.","file":"09-rlvr.bsh","impl":"default","input":"dpo","kind":"checkpoint","name":"rlvr","number":"09","order":10},{"description":"Train agent behavior using sandboxed task feedback.","file":"10-agent-rl.bsh","impl":"default","input":"rlvr","kind":"checkpoint","name":"agent-rl","number":"10","order":11},{"description":"Transfer behavior into a smaller student checkpoint.","file":"11-distill.bsh","impl":"default","input":"agent-rl","kind":"checkpoint","name":"distill","number":"11","order":12},{"description":"Package the final checkpoint and release artifacts.","file":"12-release.bsh","impl":"default","input":"distill","kind":"checkpoint","name":"release","number":"12","order":13}]}
```
exit: 0

### P-03
`source` exits 0 without output when the pinned nanochat source is already fetched.
```console
$ nanopipe source
```
exit: 0

### P-04
On an empty home, `status` defaults to the `tiny` profile and reports every selected stage pending.
```console
$ nanopipe status
01 data: pending
02 tokenizer: pending
03 pretrain: pending
04 midtrain: pending
05 longctx: pending
05a trajectories: pending
06 sft: pending
07 rm: pending
08 dpo: pending
09 rlvr: pending
10 agent-rl: pending
11 distill: pending
12 release: pending
```
exit: 0

### P-05
Refuse `status` for a profile that has no profile file.
```console
$ nanopipe status --profile nope
nanopipe: unknown profile: nope
```
exit: 2

### P-06
Refuse the fixture for any profile other than `tiny` (`smoke` is a real profile, and still refused).
```console
$ nanopipe fixture --profile smoke
nanopipe: fixture is limited to the tiny CPU profile
```
exit: 2

### P-07
Refuse to run a name that is neither in the stage table nor a stage file.
```console
$ nanopipe run nope --profile tiny
nanopipe: unknown stage: nope
```
exit: 2

### P-08
Refuse to run a known stage with an unknown profile.
```console
$ nanopipe run pretrain --profile nope
nanopipe: unknown profile: nope
```
exit: 2

### P-09
Refuse `tokenizer` when there is no data manifest (the message text is open: known issue KI-1).
```console
$ nanopipe run tokenizer --profile tiny
nanopipe: ...
```
exit: 2

### P-10
Refuse `pretrain` when the tokenizer or the data manifest is missing.
```console
$ nanopipe run pretrain --profile tiny
nanopipe: pretrain: missing tokenizer or data input
```
exit: 2

### P-11
Refuse a checkpoint stage whose input stage has no `DONE`, naming the missing file.
```console
$ nanopipe run midtrain --profile tiny
nanopipe: midtrain: missing input DONE: .../runs/tiny/03-pretrain/DONE
```
exit: 2

### P-12
On the tiny profile `data` succeeds on an empty home by creating its seed input.
```console
$ nanopipe run data --profile tiny
```
exit: 0

### P-13
After P-05 to P-12 only the successful tiny data stage is done.
```console
$ nanopipe status --profile tiny
01 data: DONE
02 tokenizer: pending
03 pretrain: pending
04 midtrain: pending
05 longctx: pending
05a trajectories: pending
06 sft: pending
07 rm: pending
08 dpo: pending
09 rlvr: pending
10 agent-rl: pending
11 distill: pending
12 release: pending
```
exit: 0

### P-14
Create the tiny fixture (its progress text is open).
```console
$ nanopipe fixture --profile tiny
```
exit: 0

### P-15
After the fixture every selected stage reports `DONE`, including side stage trajectories.
```console
$ nanopipe status
01 data: DONE
02 tokenizer: DONE
03 pretrain: DONE
04 midtrain: DONE
05 longctx: DONE
05a trajectories: DONE
06 sft: DONE
07 rm: DONE
08 dpo: DONE
09 rlvr: DONE
10 agent-rl: DONE
11 distill: DONE
12 release: DONE
```
exit: 0

### P-16
Seed a real chain with the example script: it prints one line, keeps the data and tokenizer inputs and removes every run directory.
```console
$ sh examples/seed-tiny.sh
seeded tiny: data and tokenizer inputs, no runs
```
exit: 0

### P-17
The dag chain runs `tokenizer` from the implementation root: its requirement `data` runs first, then `tokenizer`, both for real on the seeded inputs.
```console
$ bashy awd "$IMPL" -- bashy dag tokenizer
dag: 2 target(s) ok
==> data...==> tokenizer...
```
exit: 0

### P-18
Run `pretrain` on the stages' own data and tokenizer output, with a seed override.
```console
$ nanopipe run pretrain --profile tiny --seed 7
```
exit: 0

### P-19
A successful checkpoint stage leaves exactly `DONE`, `ckpt`, `log.txt` and `metrics.json` in its run directory.
```console
$ ls "$NANOPIPE_HOME/runs/tiny/03-pretrain"
DONE
ckpt
log.txt
metrics.json
```
exit: 0

### P-20
The checkpoint is the pair of files named in the stage table.
```console
$ ls "$NANOPIPE_HOME/runs/tiny/03-pretrain/ckpt"
meta_000000.json
model_000000.pt
```
exit: 0

### P-21
`metrics.json` has exactly the eleven shared keys.
```console
$ jq -c keys "$NANOPIPE_HOME/runs/tiny/03-pretrain/metrics.json"
["device","finished","input","metrics","peak_mem_bytes","profile","seed","stage","started","torch","wall_s"]
```
exit: 0

### P-22
`metrics.json` records the stage, the profile, the seed given with `--seed`, the CPU device and no GPU memory.
```console
$ jq -c '[.stage,.profile,.seed,.device,.peak_mem_bytes]' "$NANOPIPE_HOME/runs/tiny/03-pretrain/metrics.json"
["pretrain","tiny",7,"cpu",0]
```
exit: 0

### P-23
`DONE` holds the line `ok`.
```console
$ grep -x ok "$NANOPIPE_HOME/runs/tiny/03-pretrain/DONE"
ok
```
exit: 0

### P-24
Order is enforced one step ahead too: `longctx` is refused while `midtrain` has not run.
```console
$ nanopipe run longctx --profile tiny
nanopipe: longctx: missing input DONE: .../runs/tiny/04-midtrain/DONE
```
exit: 2

### P-25
`midtrain`, refused in P-11, runs now that `pretrain` is done.
```console
$ nanopipe run midtrain --profile tiny
```
exit: 0

### P-26
`status --json` is one closed object: the profile, run home and, per selected stage, number, name, run directory, state, timestamps, wall time, device, actual input and whether its run directory holds `DONE`. Stages 01 to 04 are done; longctx records its earlier refusal, while later stages are not run.
```console
$ nanopipe status --profile tiny --json
{"profile":"tiny","home":"...","stages":[{"name":"data","number":"01","done":true,"state":"done","run_dir":"...","started":"...","finished":"...","wall_s":"...","device":"...","input":"..."},{"name":"tokenizer","number":"02","done":true,"state":"done","run_dir":"...","started":"...","finished":"...","wall_s":"...","device":"...","input":"..."},{"name":"pretrain","number":"03","done":true,"state":"done","run_dir":"...","started":"...","finished":"...","wall_s":"...","device":"...","input":"..."},{"name":"midtrain","number":"04","done":true,"state":"done","run_dir":"...","started":"...","finished":"...","wall_s":"...","device":"...","input":"..."},{"name":"longctx","number":"05","done":false,"state":"refused","run_dir":"...","started":"...","finished":"...","wall_s":"...","device":null,"input":null},{"name":"trajectories","number":"05a","done":false,"state":"not_run","run_dir":"...","started":null,"finished":null,"wall_s":null,"device":null,"input":null},{"name":"sft","number":"06","done":false,"state":"not_run","run_dir":"...","started":null,"finished":null,"wall_s":null,"device":null,"input":null},{"name":"rm","number":"07","done":false,"state":"not_run","run_dir":"...","started":null,"finished":null,"wall_s":null,"device":null,"input":null},{"name":"dpo","number":"08","done":false,"state":"not_run","run_dir":"...","started":null,"finished":null,"wall_s":null,"device":null,"input":null},{"name":"rlvr","number":"09","done":false,"state":"not_run","run_dir":"...","started":null,"finished":null,"wall_s":null,"device":null,"input":null},{"name":"agent-rl","number":"10","done":false,"state":"not_run","run_dir":"...","started":null,"finished":null,"wall_s":null,"device":null,"input":null},{"name":"distill","number":"11","done":false,"state":"not_run","run_dir":"...","started":null,"finished":null,"wall_s":null,"device":null,"input":null},{"name":"release","number":"12","done":false,"state":"not_run","run_dir":"...","started":null,"finished":null,"wall_s":null,"device":null,"input":null}]}
```
exit: 0

### P-27
The dag lists `chain`, `source` and one target per stage in pipeline order. `chain` runs the effective selection; individual targets retain their requirement lists.
```console
$ bashy awd "$IMPL" -- bashy dag --list --json
{"result":{"tasks":[{"name":"chain","...":"..."},{"name":"source","...":"..."},{"name":"eval","...":"..."},{"name":"data","...":"..."},{"name":"tokenizer","requires":["data"],"...":"..."},{"name":"pretrain","requires":["data","tokenizer","source"],"...":"..."},{"name":"midtrain","requires":["pretrain"],"...":"..."},{"name":"longctx","requires":["midtrain"],"...":"..."},{"name":"trajectories","requires":["tokenizer","source"],"...":"..."},{"name":"sft","requires":["longctx"],"...":"..."},{"name":"rm","requires":["sft"],"...":"..."},{"name":"dpo","requires":["rm"],"...":"..."},{"name":"rlvr","requires":["dpo"],"...":"..."},{"name":"agent-rl","requires":["rlvr"],"...":"..."},{"name":"distill","requires":["agent-rl"],"...":"..."},{"name":"release","requires":["distill"],"...":"..."}],"...":"..."},"...":"..."}
```
exit: 0

### P-28
The minimal rung selects data, tokenizer and pretrain in pipeline order.
```console
$ PIPELINE=minimal nanopipe stages --profile tiny
01 data
02 tokenizer
03 pretrain
```
exit: 0

### P-29
An unknown stage in an override is refused before execution.
```console
$ STAGES=data,nope nanopipe stages --profile tiny
nanopipe: unknown stage: nope
```
exit: 2

### P-30
An override out of pipeline order is refused.
```console
$ STAGES=tokenizer,data nanopipe stages --profile tiny
nanopipe: stages are out of pipeline order
```
exit: 2

### P-31
Status includes only the effective selection.
```console
$ PIPELINE=minimal nanopipe status --profile tiny
01 data: DONE
02 tokenizer: DONE
03 pretrain: DONE
```
exit: 0

### P-32
The chat rung resolves SFT to the nearest earlier checkpoint.
```console
$ PIPELINE=chat nanopipe stages --profile tiny --json
{"selection":{"mode":"pipeline","value":"chat"},"stages":[{"name":"data","...":"..."},{"name":"tokenizer","...":"..."},{"name":"pretrain","...":"..."},{"name":"sft","input":"pretrain","...":"..."}]}
```
exit: 0

### P-33
An isolated checkpoint stage needs an earlier checkpoint or INIT_FROM.
```console
$ STAGES=sft nanopipe stages --profile tiny
nanopipe: sft: no earlier checkpoint and no INIT_FROM
```
exit: 2

### P-34
The default implementation is visible in the effective table.
```console
$ PIPELINE=minimal nanopipe stages --profile tiny --json
{"selection":{"mode":"pipeline","value":"minimal"},"stages":[{"name":"data","impl":"default","...":"..."},{"name":"tokenizer","impl":"default","...":"..."},{"name":"pretrain","impl":"default","...":"..."}]}
```
exit: 0

### P-35
An unregistered implementation is refused.
```console
$ PIPELINE=minimal PRETRAIN_IMPL=missing nanopipe stages --profile tiny
nanopipe: pretrain: unknown implementation: missing
```
exit: 2

### P-36
The `pretrain` run of P-18 left one `start` and one `end` in its trace (the trace also keeps the refusal of P-10 as a `fail`; P-37 shows its loop's progress).
```console
$ jq -r 'select(.event == "start" or .event == "end") | .event' "$NANOPIPE_HOME/trace/tiny/03-pretrain/trace.jsonl"
start
end
```
exit: 0

### P-37
The last progress report of `pretrain` is its final step, with nothing left to run.
```console
$ jq -c '[.stage, .step == .total, .eta_s == 0]' "$NANOPIPE_HOME/trace/tiny/03-pretrain/progress.json"
["pretrain",true,true]
```
exit: 0

### P-38
The refusal of `longctx` in P-24 is in its trace as one `fail` from the command line, with the refusal text.
```console
$ jq -c '[.event, .source, .stage, .error]' "$NANOPIPE_HOME/trace/tiny/05-longctx/trace.jsonl"
["fail","pipeline","longctx","longctx: missing input DONE: ...runs/tiny/04-midtrain/DONE"]
```
exit: 0

## Stage states and control (P-39 to P-48)

- **State.** A stage is in exactly one of `pending`, `running`, `paused`, `stopped`, `done`, `failed`, `skipped`, `refused`. The open forms `status STAGE --json` and `status --all --json` carry, per stage, `stage`, `number`, `state`, a one-line `note` on what the state means, the implementation's `algorithm` note, `resumable`, the live `progress` (`step`, `total`, `loss`, `rate`, `eta_s`, `updated`, or null) and the last trace events in `trace_tail`, plus the chain `eta`. The plain `status --json` and `stages --json` keep their closed tables (P-02, P-26).
- **Control file.** `nanopipe pause|stop STAGE` writes the word `pause` or `stop` to `trace/<profile>/<NN>-<stage>/control`; the stage's loop reads it at its next progress report. A resumable stage (pretrain) saves its resume point and exits 75 (`paused`); a stage without one treats pause as stop and exits 76 (`stopped`). The stage consumes the file.
- **Verbs.** `start`, `pause`, `resume`, `stop` and `logs` take `--json` and answer `{"ok","stage","state","message"}`; exit codes are 0 ok, 2 usage, 3 not running, 4 not resumable (`resume --restart` reruns from the start), 5 already running. `start` and `resume` run detached.
- **ETA.** `nanopipe eta --json` gives the likely and latest finish (ISO-8601 UTC, or null when a stage has no estimate), the remaining seconds and per stage `basis`: `done`, `measured` (the running loop's rate), `history` (earlier `end` wall times of the profile), `cap` (`estimate_s` in the registry) or `unknown`.

### P-39
`status STAGE --json` is the open form. The finished pretrain has state `done`, the meaning of that state, its algorithm note and no live progress, and the chain ETA rides along.
```console
$ nanopipe status pretrain --profile tiny --json
{"profile":"tiny","home":"...","stages":[{"stage":"pretrain","number":"03","state":"done","note":"Finished; the run directory holds DONE.","algorithm":"Next-token cross-entropy; Muon on hidden matrices + AdamW on the rest; warmup-stable LR (the decay is midtrain).","resumable":true,"progress":null,"trace_tail":"...","...":"..."}],"eta":"..."}
```
exit: 0

### P-40
Every implementation in the open stage table names its algorithm, and only pretrain is resumable.
```console
$ nanopipe stages --profile tiny --json --all | jq -c '[[.stages[] | select(.resumable) | .name], ([.stages[] | select(.note | length > 20)] | length)]'
[["pretrain"],13]
```
exit: 0

### P-41
Pause refuses a stage that is not running, with exit 3.
```console
$ nanopipe pause pretrain --profile tiny --json
{"ok":false,"stage":"pretrain","state":"done","message":"pretrain is not running (state done)"}
```
exit: 3

### P-42
Keep P-18's uninterrupted checkpoint, clear the run's checkpoint and resume point so the next run starts from scratch like P-18 did, and pause that run (the same seed) through its control file: it saves its resume point after the first step and exits 75.
```console
$ sh -c 'cp "$NANOPIPE_HOME/runs/tiny/03-pretrain/ckpt/model_000000.pt" "$NANOPIPE_HOME/uninterrupted.pt" && rm -r "$NANOPIPE_HOME/runs/tiny/03-pretrain/.resume" "$NANOPIPE_HOME/runs/tiny/03-pretrain/ckpt" && echo pause > "$NANOPIPE_HOME/trace/tiny/03-pretrain/control" && nanopipe run pretrain --profile tiny --seed 7'
...nanopipe: pretrain: paused (resume point saved)...
```
exit: 75

### P-43
The paused stage reports its state, its progress at step 1 of 8, that it can resume, and the `paused` trace event.
```console
$ nanopipe status pretrain --profile tiny --json | jq -c '.stages[0] | [.state, .progress.step, .progress.total, .resumable, .trace_tail[-1].event]'
["paused",1,8,true,"paused"]
```
exit: 0

### P-44
`resume` continues the paused run detached (with its own seed) from the resume point, and it ends with the same checkpoint bytes as the uninterrupted run of P-18.
```console
$ sh -c 'nanopipe resume pretrain --profile tiny > /dev/null && until [ "$(nanopipe status pretrain --profile tiny --json | jq -r ".stages[0].state")" != running ]; do sleep 1; done; nanopipe status pretrain --profile tiny --json | jq -r ".stages[0].state" && cmp "$NANOPIPE_HOME/uninterrupted.pt" "$NANOPIPE_HOME/runs/tiny/03-pretrain/ckpt/model_000000.pt" && echo same'
done
same
```
exit: 0

### P-45
The trace keeps every transition of pretrain: the run of P-18, the paused run, the resumed run.
```console
$ jq -r 'select(.event != "progress" and .event != "fail") | .event' "$NANOPIPE_HOME/trace/tiny/03-pretrain/trace.jsonl"
start
end
start
paused
start
end
```
exit: 0

### P-46
A stage without a resume point treats pause as stop: midtrain exits 76 as `stopped`.
```console
$ sh -c 'echo pause > "$NANOPIPE_HOME/trace/tiny/04-midtrain/control" && nanopipe run midtrain --profile tiny'
...nanopipe: midtrain: stopped (not resumable: resume reruns it from the start)...
```
exit: 76

### P-47
`resume` refuses a stage that is not resumable unless `--restart` asks for a rerun from the start: exit 4.
```console
$ nanopipe resume midtrain --profile tiny --json
{"ok":false,"stage":"midtrain","state":"stopped","message":"midtrain is not resumable; `nanopipe resume midtrain --restart` reruns it from the start"}
```
exit: 4

### P-48
The run ETA labels each stage's estimate: done stages, midtrain from its earlier wall time (P-25), and an honest `unknown` for stages with no rate, history or cap, which leaves the likely finish null.
```console
$ nanopipe eta --profile tiny --json | jq -c '[.likely, [.stages[] | [.stage, .basis]][0:6]]'
[null,[["data","done"],["tokenizer","done"],["pretrain","done"],["midtrain","history"],["longctx","unknown"],["trajectories","unknown"]]]
```
exit: 0

## Input and output folders (P-49 to P-54)

Owner shaping 2026-11-30: "pipeline ui enhancement: add links to the input/output folder/files so one could view/open". The console shows these folders to people; agents use these verbs. `nanopipe files STAGE [--json] [--profile P]` lists the stage's input folder, resolved the way `run` resolves it (the `data` or `tokenizer` folder, an earlier stage's run directory, or `INIT_FROM`), and its run directory, each with its files: relative path, size and modified time (open values). An `hf:` input and a stage with no input are not local folders. `nanopipe open STAGE [--input|--output] [--json]` shows one folder in the OS file manager; `NANOPIPE_OPENER` names another command for it. Exit codes: 0 ok, 2 usage, 3 the folder does not exist yet (`files`: the run directory), 4 not a local folder, 5 no file manager. These assertions follow P-48: pretrain is done and release has never run.

### P-49
`files` names pretrain's input (the tokenizer folder) and lists its run directory.
```console
$ sh -c 'nanopipe files pretrain --profile tiny --json | jq -c "[.input.spec, .input.local, (.input.path | endswith(\"/tokenizer/tiny\")), .output.exists, ([.output.files[].path] | index(\"DONE\") != null)]"'
["tokenizer",true,true,true,true]
```
exit: 0

### P-50
A stage that has not run yet has no folders; `files` says so and exits 3.
```console
$ nanopipe files release --profile tiny
input: .../runs/tiny/11-distill (not created yet)
output: .../runs/tiny/12-release (not created yet)
```
exit: 3

### P-51
`open` hands the run directory to the file manager command.
```console
$ sh -c 'NANOPIPE_OPENER=true nanopipe open pretrain --profile tiny --json | jq -c "[.ok, .which, (.path | endswith(\"/runs/tiny/03-pretrain\"))]"'
[true,"output",true]
```
exit: 0

### P-52
`open` refuses a folder that does not exist yet: exit 3.
```console
$ nanopipe open release --profile tiny --json
{"ok":false,"stage":"release","which":"output","path":"...","message":"..."}
```
exit: 3

### P-53
`open --input` refuses a stage whose input is not a local folder: exit 4.
```console
$ nanopipe open data --input --profile tiny
nanopipe: data: the input is not a local folder: none
```
exit: 4

### P-54
`files` needs a stage (so does `open`).
```console
$ nanopipe files --profile tiny
nanopipe: files requires a stage
```
exit: 2
