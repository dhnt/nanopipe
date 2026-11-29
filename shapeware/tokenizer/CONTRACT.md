# Tokenizer stage (02) surface contract

## Rules

Run every command with the spec folder as the working directory.
Each `$` line runs as its own shell step with no shell state carried
between steps, so the contract never depends on ambient environment:
every `nanopipe` invocation pins its state directory with
`env NANOPIPE_HOME="$PWD/.nanopipe"` (an absolute scratch directory
under the working directory; absolute because `nanopipe run` executes
the stage file with the repository root as its working directory,
while `fixture` and `status` run in the spec folder), and every file
path is relative to the working directory.
`nanopipe` must resolve on `PATH` (`conform mutate --path` points at
the repository root; `conform cert` shims the `nanopipe` binary from
its reference and candidate commands).

F-01 wipes `.nanopipe` first, so each run starts clean with or without
an external `--reset-cmd`. Each assertion builds the tiny data mix,
trains the tokenizer, and runs the `tiny` profile on CPU. The
`--profile` flag selects the profile for the `fixture`, `run`, and
`status` verbs, and `--json` selects the JSON form of `status` and of
the `examples/metrics.py` helper. All JSON objects in this contract are
closed: only the listed keys may appear, and every listed key must be
present. Metric values are open values marked `"..."`; the contract
pins the key sets, the exit codes, the written artifacts, and the
refusal without input.

### F-01
Train the tiny tokenizer on the published data mix.
```console
$ rm -rf .nanopipe
$ env NANOPIPE_HOME="$PWD/.nanopipe" nanopipe fixture --profile tiny
$ rm -rf .nanopipe/runs
$ env NANOPIPE_HOME="$PWD/.nanopipe" nanopipe run data --profile tiny
$ env NANOPIPE_HOME="$PWD/.nanopipe" nanopipe run tokenizer --profile tiny
```
exit: 0

### F-02
Report the tokenizer stage metrics record with its fixed key set.
```console
$ python3 examples/metrics.py --json .nanopipe/runs/tiny/02-tokenizer/metrics.json
{
  "device": "cpu",
  "finished": "...",
  "input": "...",
  "metrics": {
    "bytes_per_token": "...",
    "eval_bytes": "...",
    "eval_rows": "...",
    "eval_tokens": "...",
    "input_rows": "...",
    "target_vocab": "...",
    "train_rows": "...",
    "vocab_size": "..."
  },
  "peak_mem_bytes": "...",
  "profile": "tiny",
  "seed": 42,
  "stage": "tokenizer",
  "started": "...",
  "torch": "...",
  "wall_s": "..."
}
```
exit: 0

### F-03
Show the pipeline status with data and tokenizer done and later stages pending.
```console
$ env NANOPIPE_HOME="$PWD/.nanopipe" nanopipe status --profile tiny --json | jq -c '{profile,stages:[.stages[]|{name,number,done}]}'
{"profile":"tiny","stages":[{"name":"data","number":"01","done":true},{"name":"tokenizer","number":"02","done":true},{"name":"pretrain","number":"03","done":false},{"name":"midtrain","number":"04","done":false},{"name":"longctx","number":"05","done":false},{"name":"trajectories","number":"05a","done":false},{"name":"sft","number":"06","done":false},{"name":"rm","number":"07","done":false},{"name":"dpo","number":"08","done":false},{"name":"rlvr","number":"09","done":false},{"name":"agent-rl","number":"10","done":false},{"name":"distill","number":"11","done":false},{"name":"release","number":"12","done":false}]}
```
exit: 0

### F-04
Publish the tokenizer file and the run records.
```console
$ python3 examples/artifacts.py --check .nanopipe/tokenizer/tiny/tokenizer.pkl .nanopipe/runs/tiny/02-tokenizer/metrics.json .nanopipe/runs/tiny/02-tokenizer/DONE
artifacts-ok
```
exit: 0

### F-05
Refuse a tokenizer run without a data manifest, with a clear reason (owner, spec v2).
```console
$ rm -f .nanopipe/data/tiny/manifest.json
$ env NANOPIPE_HOME="$PWD/.nanopipe" nanopipe run tokenizer --profile tiny
nanopipe: tokenizer: missing data input
```
exit: 2
