# Pretrain stage (03) surface contract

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
trains the tokenizer, runs a few pretraining steps, and runs the
`tiny` profile on CPU. The
`--profile` flag selects the profile for the `fixture`, `run`, and
`status` verbs, and `--json` selects the JSON form of `status` and of
the `examples/metrics.py` helper. All JSON objects in this contract are
closed: only the listed keys may appear, and every listed key must be
present. Metric values are open values marked `"..."`; the contract
pins the key sets, the exit codes, the written artifacts, and the
refusal without input.

### F-01
Run a few pretraining steps on the tiny mix and tokenizer.
```console
$ rm -rf .nanopipe
$ env NANOPIPE_HOME="$PWD/.nanopipe" nanopipe fixture --profile tiny
$ rm -rf .nanopipe/runs
$ env NANOPIPE_HOME="$PWD/.nanopipe" nanopipe run data --profile tiny
$ env NANOPIPE_HOME="$PWD/.nanopipe" nanopipe run tokenizer --profile tiny
$ env NANOPIPE_HOME="$PWD/.nanopipe" nanopipe run pretrain --profile tiny
```
exit: 0

### F-02
Report the pretrain stage metrics record with its fixed key set.
```console
$ python3 examples/metrics.py --json .nanopipe/runs/tiny/03-pretrain/metrics.json
{
  "device": "cpu",
  "finished": "...",
  "input": "...",
  "metrics": {
    "attention": "...",
    "dtype": "...",
    "final_loss": "...",
    "initial_loss": "...",
    "modded_nanogpt_tricks": "...",
    "optimizer": "...",
    "schedule_phase": "...",
    "stable_steps": "...",
    "steps": "...",
    "tokens": "...",
    "tokens_per_s": "...",
    "train_loss": "...",
    "warmup_steps": "..."
  },
  "peak_mem_bytes": "...",
  "profile": "tiny",
  "seed": 42,
  "stage": "pretrain",
  "started": "...",
  "torch": "...",
  "wall_s": "..."
}
```
exit: 0

### F-03
Show the pipeline status with data, tokenizer, and pretrain done and later stages pending.
```console
$ env NANOPIPE_HOME="$PWD/.nanopipe" nanopipe status --profile tiny --json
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
      "done": true,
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
Publish the checkpoint, and the run records.
```console
$ python3 examples/artifacts.py --check .nanopipe/runs/tiny/03-pretrain/ckpt/model_000000.pt .nanopipe/runs/tiny/03-pretrain/ckpt/meta_000000.json .nanopipe/runs/tiny/03-pretrain/metrics.json .nanopipe/runs/tiny/03-pretrain/DONE
artifacts-ok
```
exit: 0

### F-05
Refuse to pretrain when the tokenizer file is missing.
```console
$ rm -f .nanopipe/tokenizer/tiny/tokenizer.pkl
$ env NANOPIPE_HOME="$PWD/.nanopipe" nanopipe run pretrain --profile tiny
nanopipe: pretrain: missing tokenizer or data input
```
exit: 2
