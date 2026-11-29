# nanopipe eval contract (`CONTRACT.md`)

Behavioural specification for the `eval` surface of nanopipe (stage 00): evaluate a checkpoint and write `metrics.json` with a fixed key set. It has two forms, the stage form `nanopipe run eval --profile P [--seed S]` and the command form `nanopipe eval RUN_DIR [--profile P] [--json]`. The reference is the nanopipe repository at commit `6b2405b2a6b9bf1bf130dd8091427a24e4c44ae0`. The assertions check structure (exit codes, refusals, the key sets, the files written), never model quality: every score is an open value.

## How assertions are judged

- **State model.** The assertions run in order against one data folder. A run starts with `NANOPIPE_HOME` set to an absolute path that does not exist yet, and the judge removes that folder before every run. E-01 to E-03 see an empty home, E-04 creates the tiny fixture (a random-initialised checkpoint for every checkpoint stage), E-05 evaluates and E-06 to E-09 read what E-05 wrote. E-10 evaluates a second time.
- **Venue.** The working directory is a scratch folder that holds a copy of `examples/`. `nanopipe` is on `PATH`. `HOME` and `TMPDIR` are throwaway folders. The tools `ls`, `grep` and `jq` are on `PATH`; they only read what an earlier step wrote. `bashy` is on `PATH`: the stage form runs through it and the Bash# suite uses it as its checker.
- **Profile.** Every assertion uses the `tiny` profile on the CPU: three tasks per domain suite, 16 new tokens, no general benchmark. No assertion needs a GPU or a download.
- **Comparison.** A command that carries `--json` and has a JSON block is compared structurally, in any key order. `"..."` as a value matches any value, and `"...": "..."` allows additional keys; an object without that marker is closed. E-10 is open because its full key set is already fixed, closed, by E-07 on the file the same code writes. Every other block is compared as text against standard output followed by standard error; `...` matches any text. An assertion with an empty block checks the exit code only.
- **Open values.** Every `*_score`, `bashsharp_check_rate`, `params`, `domain_manifest_sha256`, the `todo` entries, `started`, `finished`, `wall_s` and `torch` are open values. Whether the `todo` suite runs depends on the venue (see the known issues), so the contract fixes none of `todo_score`, `todo_n` and `skipped.todo`.

## Output rules

- **Streams.** Standard output carries the result only: nothing in the stage form, and with `--json` in the command form exactly one JSON object on one line, the same record that is written to `metrics.json`. Progress goes to standard error and is never fixed by the contract.
- **Errors.** A refusal prints one line starting with `nanopipe: ` on standard error, prints nothing on standard output, and exits 2. Exit 0 means the evaluation ran and its files were written.
- **`--json`** (command form) prints the record. Without it the command form prints nothing on standard output.
- **`--profile NAME`** selects the profile, as in the pipeline surface; it is required in the stage form and defaults to `tiny` in the command form.
- **`--seed N`** (stage form) replaces the profile's `SEED` and is recorded in the record (E-05, E-08). The command form always uses the profile's seed (42 on `tiny`, E-10).

## Definitions (input)

- **Run directory.** The checkpoint to evaluate is named by a run directory: a directory that holds `ckpt/model_*.pt` (the nanochat checkpoint format with its `meta_*.json`), or that holds `model_*.pt` itself. It is chosen by, in this order: the `RUN_DIR` argument (command form), the environment variable `NANOPIPE_EVAL_RUN`, the profile's pretrain run `runs/<profile>/03-pretrain` under `NANOPIPE_HOME`. Give paths as absolute paths in the stage form, which resolves a relative path against the implementation root.
- **Refusals, decided in this order.** (1) The path is not an existing directory: `nanopipe: eval: checkpoint run directory not found: <path>`. A plain file is not a directory: [`examples/not-a-run-dir.txt`](examples/not-a-run-dir.txt) is refused by this rule (E-02), and so is the missing default run on an empty home (E-01). (2) The directory holds no checkpoint: `nanopipe: eval: no checkpoint (ckpt/model_*.pt) under <path>`. Boundary pair: the folder `examples`, a directory without a checkpoint, passes rule 1 and is refused by rule 2 (E-03); a fixture run directory holds `ckpt/model_000000.pt` and is accepted (E-05, E-10).
- **Any checkpoint.** `eval` is outside the stage order: it does not ask for a `DONE` in the directory it reads, and any stage's run directory is a valid input (E-10 evaluates the `06-sft` run).
- **Suites.** The general suites are exactly `core`, `gsm8k`, `humaneval`, `mbpp`; they run only when named in the profile key `EVAL_GENERAL` (a comma list) and are otherwise skipped with the reason `not requested (EVAL_GENERAL)`. The domain suites are exactly `bash`, `bashsharp`, `todo`; they always run on the task files the repository ships in `data/eval/` (`<suite>.jsonl` with a fixed `train` or `heldout` split per task, and `manifest.json` with their hashes), on the split named by `EVAL_SPLIT` (default `heldout`), at most `EVAL_DOMAIN_LIMIT` tasks each. The task files are data of the surface: an implementation ships them unchanged and does not re-create them.
- **Outputs.** A successful evaluation leaves `runs/<profile>/00-eval/` under `NANOPIPE_HOME` holding exactly `DONE` (the line `ok`, written last), `log.txt` and `metrics.json` (E-06, E-09). There is one `00-eval` directory per profile: each evaluation replaces the one before it.
- **The record** (`metrics.json`, and the `--json` output) is one JSON object with exactly the eleven shared keys `stage`, `profile`, `seed`, `input`, `started`, `finished`, `wall_s`, `device`, `torch`, `peak_mem_bytes`, `metrics`. `stage` is `eval` and `input` is the run directory that was evaluated.
- **The metric keys.** `metrics` has exactly these twenty keys: for each of the seven suites `<suite>_score` (a number from 0 to 1, or null when the suite did not run) and `<suite>_n` (the number of tasks judged, 0 when it did not run); `bashsharp_check_rate` (the share of Bash# answers that pass the syntax check); `split`; `params` (the parameter count of the model); `max_new_tokens`; `skipped` (an object from suite name to the reason it did not run); `domain_manifest_sha256` (the hash of the held-out task set, for decontamination). E-07 is the whole list.

## Not asserted here

- A general suite that was requested but cannot run (no network, data not cached) is recorded in `skipped` with the error, and the evaluation still exits 0. The tiny profile requests none.
- An unknown name in `EVAL_GENERAL` is refused with exit 2 before the model is loaded; that failed run removes `DONE` and `log.txt` and leaves the earlier `metrics.json` in place.
- The scores themselves, and that a judge accepts a reference solution and rejects a wrong one (the repository's `tests/test_eval.py` covers the judges).

### E-01
The stage form on an empty home refuses: the default input, the profile's pretrain run, does not exist.
```console
$ nanopipe run eval --profile tiny
nanopipe: eval: checkpoint run directory not found: .../runs/tiny/03-pretrain
```
exit: 2

### E-02
The command form refuses a path that is not a directory (here an existing plain file), naming the path as given.
```console
$ nanopipe eval examples/not-a-run-dir.txt --json
nanopipe: eval: checkpoint run directory not found: examples/not-a-run-dir.txt
```
exit: 2

### E-03
The command form refuses a directory that holds no checkpoint.
```console
$ nanopipe eval examples --json
nanopipe: eval: no checkpoint (ckpt/model_*.pt) under examples
```
exit: 2

### E-04
Create the tiny fixture, which gives every checkpoint stage a run directory with a checkpoint.
```console
$ nanopipe fixture --profile tiny
```
exit: 0

### E-05
The stage form evaluates the profile's pretrain run with a seed override and prints nothing on standard output.
```console
$ nanopipe run eval --profile tiny --seed 7
```
exit: 0

### E-06
The evaluation leaves exactly `DONE`, `log.txt` and `metrics.json` in the eval run directory (no checkpoint: eval writes none).
```console
$ ls "$NANOPIPE_HOME/runs/tiny/00-eval"
DONE
log.txt
metrics.json
```
exit: 0

### E-07
`metrics.json` has exactly the eleven shared keys, and `metrics` exactly the twenty eval metric keys.
```console
$ jq -c '[keys, (.metrics|keys)]' "$NANOPIPE_HOME/runs/tiny/00-eval/metrics.json"
[["device","finished","input","metrics","peak_mem_bytes","profile","seed","stage","started","torch","wall_s"],["bash_n","bash_score","bashsharp_check_rate","bashsharp_n","bashsharp_score","core_n","core_score","domain_manifest_sha256","gsm8k_n","gsm8k_score","humaneval_n","humaneval_score","max_new_tokens","mbpp_n","mbpp_score","params","skipped","split","todo_n","todo_score"]]
```
exit: 0

### E-08
The record names the stage, the profile, the seed given with `--seed`, the CPU device, no GPU memory and the pretrain run as input; on the tiny profile it used the held-out split, 16 new tokens and three tasks for each of `bash` and `bashsharp`; the general suite `core` did not run (0 tasks, null score, reason recorded).
```console
$ jq -c '[.stage,.profile,.seed,.device,.peak_mem_bytes,(.input|endswith("/runs/tiny/03-pretrain")),.metrics.split,.metrics.max_new_tokens,.metrics.bash_n,.metrics.bashsharp_n,.metrics.core_n,.metrics.core_score,.metrics.skipped.core]' "$NANOPIPE_HOME/runs/tiny/00-eval/metrics.json"
["eval","tiny",7,"cpu",0,true,"heldout",16,3,3,0,null,"not requested (EVAL_GENERAL)"]
```
exit: 0

### E-09
`DONE` holds the line `ok` (the fixture's marker for this stage held `fixture`; the evaluation replaced it).
```console
$ grep -x ok "$NANOPIPE_HOME/runs/tiny/00-eval/DONE"
ok
```
exit: 0

### E-10
The command form evaluates any stage's run directory, here the `06-sft` run, and prints the record as one JSON object: the stage is `eval`, the input is the directory given, the seed is the profile's.
```console
$ nanopipe eval "$NANOPIPE_HOME/runs/tiny/06-sft" --json
{"stage":"eval","seed":42,"input":".../runs/tiny/06-sft","...":"..."}
```
exit: 0

## General benchmark extension (SH1b)

Requested suites on tiny use three authored, eval-only sample items per suite, never downloaded benchmark rows. Other profiles load only the THIRD_PARTY.md revisions, cached under NANOPIPE_HOME/eval/hub. CORE uses nanochat.core_eval on the cleared MMLU, ARC-Easy and ARC-Challenge subset, zero-shot, reporting item-weighted accuracy (not the full DCLM centered metric). EVAL_GENERAL_LIMIT caps total items per suite; zero means all, negative limits are refused. Missing data or sandbox records null/0 and a reason. HumanEval/MBPP execute only through the sandbox runner: oci by default with EVAL_OCI_IMAGE; local is UNSAFE and requires tiny plus EVAL_UNSAFE_LOCAL_TEST=1. Test assertions explicitly opt into that backend. No eval-only rows enter training. Todo remains skipped pending bashy issue 47152899 (fresh-HOME self-clone).

### E-11
Unknown general suite is refused.
```console
$ EVAL_GENERAL=bogus nanopipe eval "$NANOPIPE_HOME/runs/tiny/03-pretrain" --json
nanopipe: eval: unknown EVAL_GENERAL suites: ['bogus']
```
exit: 2

### E-12
Run the offline samples through the real checkpoint; the local sandbox is explicitly unsafe and test-only.
```console
$ EVAL_GENERAL=core,gsm8k,humaneval,mbpp EVAL_GENERAL_LIMIT=2 EVAL_CODE_BACKEND=local EVAL_UNSAFE_LOCAL_TEST=1 nanopipe eval "$NANOPIPE_HOME/runs/tiny/03-pretrain" --json
{"metrics":{"core_n":2,"gsm8k_n":2,"humaneval_n":2,"mbpp_n":2,"...":"..."},"...":"..."}
```
exit: 0

### E-13
Every requested suite has a score in range and no skipped entry.
```console
$ jq -c '[.metrics as $m | ["core","gsm8k","humaneval","mbpp"][] as $s | ($m[$s + "_score"] | type == "number" and . != null), ($m[$s + "_score"] >= 0 and $m[$s + "_score"] <= 1), ($m.skipped | has($s) | not)]' "$NANOPIPE_HOME/runs/tiny/00-eval/metrics.json"
[true,true,true,true,true,true,true,true,true,true,true,true]
```
exit: 0

### E-14
Missing OCI image skips code suites without executing answers on the host.
```console
$ EVAL_GENERAL=humaneval,mbpp EVAL_OCI_IMAGE='' nanopipe eval "$NANOPIPE_HOME/runs/tiny/03-pretrain" --json
{"metrics":{"humaneval_n":0,"humaneval_score":null,"mbpp_n":0,"mbpp_score":null,"skipped":{"humaneval":"SandboxError: EVAL_OCI_IMAGE is required for the oci sandbox","mbpp":"SandboxError: EVAL_OCI_IMAGE is required for the oci sandbox","...":"..."},"...":"..."},"...":"..."}
```
exit: 0

### E-15
Local code execution cannot be enabled without the explicit test opt-in.
```console
$ EVAL_GENERAL=humaneval EVAL_CODE_BACKEND=local nanopipe eval "$NANOPIPE_HOME/runs/tiny/03-pretrain" --json
{"metrics":{"humaneval_n":0,"humaneval_score":null,"skipped":{"humaneval":"SandboxError: UNSAFE local backend requires tiny and EVAL_UNSAFE_LOCAL_TEST=1","...":"..."},"...":"..."},"...":"..."}
```
exit: 0

### E-16
Todo remains blocked by the tracked upstream issue.
```console
$ jq -c '[.metrics.todo_n,.metrics.todo_score,.metrics.skipped.todo]' "$NANOPIPE_HOME/runs/tiny/00-eval/metrics.json"
[0,null,"blocked by bashy issue 47152899 (fresh-HOME self-clone)"]
```
exit: 0

### E-17
Evaluation leaves no temporary HOME behind. Verify the judge-supplied TMPDIR exists and evaluation completed before inspecting that directory.
```console
$ python3 -c 'import json, os; from pathlib import Path; tmp = Path(os.environ["TMPDIR"]); run = Path(os.environ["NANOPIPE_HOME"]) / "runs/tiny/00-eval"; assert tmp.is_dir(); assert (run / "DONE").read_text().strip() == "ok"; assert json.loads((run / "metrics.json").read_text())["stage"] == "eval"; assert not list(tmp.rglob("np-home-*")); print("evaluation complete; no temporary homes")'
evaluation complete; no temporary homes
```
exit: 0
