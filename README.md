# nanopipe

A small LLM training pipeline with the same stages as current frontier models (DeepSeek, Kimi, GLM, Qwen,
OLMo and others), at [nanochat](https://github.com/karpathy/nanochat) scale, meant to run end to end on
**one machine with 128 GB of memory and an AMD GPU** (Strix Halo class). Plan: [`docs/plan.md`](docs/plan.md);
GPU host setup and safety rules: [`docs/gpu-host.md`](docs/gpu-host.md).

**Status:** every stage is implemented and runs end to end on CPU with the `tiny` profile; the `smoke` run on
the GPU host is the Phase-1 milestone. Model quality at this scale is modest by design: each stage must move
its own metric.

## Offline updates

Prepare a [verified offline bundle](docs/bundle.md), enable
`NANOPIPE_OFFLINE=1`, then [ingest feedback](docs/ingest.md) and
[train, evaluate or roll back versions](docs/increment.md).
The opt-in side stage uses the active training champion. See
[offline resources and model mirrors](docs/offline.md) for prerequisites.

## The stages

| # | Stage | What it does |
|---|---|---|
| 00 | eval | General benchmarks plus held-out domain tasks (bash, Bash#, todo/sprint workflows) |
| 01 | data | Mix web, code and math data; MinHash dedup; n-gram decontamination |
| 02 | tokenizer | Own BPE tokenizer, 32–64k vocabulary |
| 03 | pretrain | Dense transformer, Muon + AdamW, warmup-stable-decay schedule |
| 04 | mid-train | Annealing on up-weighted code, bash, Bash# and tool-call data |
| 05 | long context | 2k → 8k → 16k curriculum |
| 05a | trajectories | Teacher episodes in the sandbox → SFT set, preference pairs (side stage) |
| 06 | SFT | Instruction, reasoning and tool-use trajectories from a local open-weight teacher |
| 06b | decide | Calibrated typed decisions (choice, score, yes/no) in one forward pass: cosine head on a checkpoint (side stage) |
| 07 | reward model | Bradley–Terry reward model trained on AI-feedback and verifier-ranked pairs |
| 08 | DPO | Preference tuning on strong-vs-weak pairs |
| 09 | RLVR | GRPO with DAPO-style fixes; rewards from tests and checkers |
| 10 | agentic RL | Multi-turn tasks in a network-less container sandbox |
| 11 | distill / merge | Consolidate the RL checkpoints |
| 12 | safety + release | Refusal set, safetensors export, local OpenAI-compatible server (GGUF is blocked by the architecture; see the stage) |
| 13 | increment | Fine-tune a candidate on feedback and replay, with optional DPO (side stage) |

Each stage is a [Bash#](https://github.com/qiangli/bashy) file. The Python inside each one comes, in fenced
blocks, from nanochat and other permissively licensed projects (see [`NOTICE`](NOTICE)). A literate `dag.md`
chains the stages, so `bashy dag --list` shows the whole pipeline and any stage can be re-run.

## Quick start

Install bashy and [uv](https://github.com/astral-sh/uv), then run:

```bash
uv sync --extra test
./nanopipe source
uv run pytest -m "not slow"
./nanopipe stages --json
NANOPIPE_HOME=./.nanopipe ./nanopipe fixture --profile tiny
./nanopipe run pretrain --profile tiny
./nanopipe status --profile tiny --json
```

`bashy dag --list` shows the source prerequisite and 13 ordered stages. A stage can also be run as
`bashy --bashsharp stages/03-pretrain.bsh --profile tiny`. Its Python fence calls
the shared package; each stage refuses a missing input with exit 2. `fixture`
creates tiny data, tokenizer files, and checkpoint inputs for isolated stage work.
The fixture and stubs are for interface tests, not model training. The `source`
target fetches the exact nanochat commit into ignored `third_party/nanochat`.
nanochat at this commit has no build backend, so the optional uv git dependency
records the pin while `nanopipe source` supplies the importable source.
For Linux CPU development use `uv sync --extra cpu --extra test`; the `cpu`
extra selects the PyTorch CPU wheel index. For the approved ROCm host, select
a matching PyTorch ROCm wheel from the official ROCm wheel index and record the
version for the run; do not use the CPU extra there.

Set `NANOPIPE_HOME` to choose the output root (default `./.nanopipe`). Runs write
`runs/<profile>/<NN>-<stage>/{ckpt,metrics.json,log.txt,DONE}`.
Each run also appends `start`, `progress`, `end` or `fail` events to
`trace/<profile>/<NN>-<stage>/trace.jsonl`, keeps the loop's latest report in `progress.json` there,
and prints one progress line to stderr at most every `NANOPIPE_PROGRESS_S` seconds
(default 60; always the first and last step).

### Inspect and control a long run (agents first; the page calls the same verbs)

```bash
./nanopipe start pretrain --profile tiny --json   # detached; pid in trace/<profile>/<NN>-<stage>/pid
./nanopipe start --chain --profile tiny           # the whole selection, detached (trace/<profile>/chain.pid)
./nanopipe status pretrain --json                 # state, note, algorithm, progress, trace tail, run ETA
./nanopipe status --all --json                    # every stage, plus the chain ETA under "eta"
./nanopipe eta --json                             # likely and latest finish (ISO UTC), per-stage basis
./nanopipe pause pretrain                         # save the resume point and exit 75 (state paused)
./nanopipe resume pretrain                        # continue from it, detached; --chain continues the chain
./nanopipe stop pretrain [--now]                  # graceful at the next check (exit 76); --now sends SIGTERM
./nanopipe logs pretrain [--trace] [--follow]
```

A stage is in exactly one state: pending, running, paused, stopped, done, failed, skipped or refused.
Pause and stop write `control` in the stage's trace folder; the loop reads it through
`core.progress` (every `NANOPIPE_CONTROL_S` seconds, default 2). Only stages marked `resumable` in
`stages/stages.yaml` (pretrain) pause; the others treat pause as stop, and `resume STAGE --restart`
reruns them from the start (without `--restart`, exit 4). A chain stops advancing at a paused or
stopped stage. Every verb takes `--json` and answers `{"ok","stage","state","message"}`; exit codes:
0 ok, 2 usage, 3 not running, 4 not resumable, 5 already running. The ETA basis is, in order, the
running loop's measured rate, the stage's earlier `end` wall times for the profile, then an optional
`estimate_s` in `stages/stages.yaml` (seconds, or `{profile: seconds}`) as the upper bound; with none
of these a stage's estimate is `unknown` and the chain's finish is `null`. The plain
`status [--json]` and `stages --json` stay the closed tables of the pipeline contract; the open
forms (`--all`, `status STAGE`) carry the state notes, the algorithm `note` of each implementation,
progress and the ETA.
The tiny fixture writes `shard_*.parquet`, `tokenizer.pkl`, and nanochat
`model_000000.pt`/`meta_000000.json` checkpoints. Stage stubs pass a real
checkpoint forward without training. `DONE` is
written last after a successful stage. `profiles/tiny.env` uses CPU; `smoke`,
`pass1`, and `target` request CUDA, which also covers ROCm in PyTorch. The
shared stage table is [`stages/stages.yaml`](stages/stages.yaml); the full
interface is in [`docs/plan.md`](docs/plan.md#5a-interfaces-every-stage-shares-set-by-s1-frozen-before-s2s12-start).

`stages/05a-trajectories.bsh` is a side stage that writes teacher trajectories, preference pairs and a
dataset card for stages 06 to 08; see [`data/trajectories/README.md`](data/trajectories/README.md).

`stages/06b-decide.bsh` is a side stage, run on demand (`./nanopipe run decide --profile P`), that trains a
calibrated typed-decision head on the profile's SFT run, or on `INIT_FROM` (a completed run, or a pinned
permissive Hugging Face model `hf:<org>/<name>@<sha>`). It writes `decider/` and metrics (accuracy, Brier, ECE,
flips under reversed options, latency) and feeds no later stage; see [`docs/plan-decide.md`](docs/plan-decide.md).
`./nanopipe decide --profile P --json < question.json` answers one typed question with that decider (or the
one of `--run DIR`) and prints `{type, probabilities, answer}` (plus `value` for a score question); its contract
is [`shapeware/decide/`](shapeware/decide/).

Long GPU runs belong only on the approved GPU host after the host safety gate.

The pass-1 cloud run is driven by `tools/cloud/pass1.bsh` (`--help` lists the settings, which come from the
environment). `--dry-run` proves the launch request and prints the plan and the cost projection without
spending; `run --go` is the paid run and needs the conductor's go. `./nanopipe source --profile pass1` fetches
the cleared code repositories the profile names in `DATA_CODE_REPOS`.

A running cloud run is inspected and steered through its private prefix alone, with no SSH:
`pass1.bsh status RUN_ID [--json]` prints the state, stage, progress (step/total, loss, stage ETA), spend,
the spend projected at the likely and latest finish, and the run ETA (`nanopipe eta` on the instance, the latest
finish capped at the run deadline); `pass1.bsh logs RUN_ID STAGE [--trace]` prints the synced stage log or
trace. `pass1.bsh pause|resume|stop RUN_ID [--stage S]` writes `runs/RUN_ID/control.json`, which the
instance heartbeat applies within `PASS1_BEAT_S` through `nanopipe pause|resume|stop` and records in `run.log`
and `status.json` (`.controls`). A paused run keeps its instance and still counts against the spend stop and the
wall cap (the launcher's POLL line shows `run=paused` and appends `eta=<likely> latest=<latest>`); `stop` ends the
chain gracefully, syncs and terminates; `terminate` stays the hard stop.

## Licence

MIT. See [`NOTICE`](NOTICE) and `THIRD_PARTY.md` for source licences.
