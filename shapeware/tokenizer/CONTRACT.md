# Tokenizer stage (02) surface contract

## Rules

Run every command with the spec folder as the working directory and
`NANOPIPE_HOME` pointing at a scratch directory; wipe that scratch
directory before each run. `nanopipe` must resolve on `PATH`
(`conform mutate --path` points at the repository root; `conform cert`
shims the `nanopipe` binary from its reference and candidate commands).

Each assertion builds the tiny data mix, trains the tokenizer, and runs
the `tiny` profile on CPU. The `--profile` flag selects the profile for
the `fixture`, `run`, and `status` verbs, and `--json` selects the JSON
form of `status` and of the `examples/metrics.py` helper. All JSON
objects in this contract are closed: only the listed keys may appear,
and every listed key must be present. Metric values are open values
marked `"..."`; the contract pins the key sets, the exit codes, the
written artifacts, and the refusal without input.

### F-01
Train the tiny tokenizer on the published data mix.
```console
$ nanopipe fixture --profile tiny
$ rm -rf "${NANOPIPE_HOME:?}/runs"
$ nanopipe run data --profile tiny
$ nanopipe run tokenizer --profile tiny
```
exit: 0

### F-02
Report the tokenizer stage metrics record with its fixed key set.
```console
$ python3 examples/metrics.py --json "$NANOPIPE_HOME/runs/tiny/02-tokenizer/metrics.json"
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
$ nanopipe status --profile tiny --json
{
  "profile": "tiny",
  "stages": [
    {
      "done": false,
      "name": "eval",
      "number": 0
    },
    {
      "done": true,
      "name": "data",
      "number": 1
    },
    {
      "done": true,
      "name": "tokenizer",
      "number": 2
    },
    {
      "done": false,
      "name": "pretrain",
      "number": 3
    },
    {
      "done": false,
      "name": "midtrain",
      "number": 4
    },
    {
      "done": false,
      "name": "longctx",
      "number": 5
    },
    {
      "done": false,
      "name": "sft",
      "number": 6
    },
    {
      "done": false,
      "name": "rm",
      "number": 7
    },
    {
      "done": false,
      "name": "dpo",
      "number": 8
    },
    {
      "done": false,
      "name": "rlvr",
      "number": 9
    },
    {
      "done": false,
      "name": "agent-rl",
      "number": 10
    },
    {
      "done": false,
      "name": "distill",
      "number": 11
    },
    {
      "done": false,
      "name": "release",
      "number": 12
    }
  ]
}
```
exit: 0

### F-04
Publish the tokenizer file and the run records.
```console
$ python3 examples/artifacts.py --check "$NANOPIPE_HOME/tokenizer/tiny/tokenizer.pkl" "$NANOPIPE_HOME/runs/tiny/02-tokenizer/metrics.json" "$NANOPIPE_HOME/runs/tiny/02-tokenizer/DONE"
artifacts-ok
```
exit: 0

### F-05
Refuse to train the tokenizer when the data manifest is missing.
```console
$ rm -f "${NANOPIPE_HOME:?}/data/tiny/manifest.json"
$ nanopipe run tokenizer --profile tiny
nanopipe: ... No such file or directory: ...
```
exit: 2
