# nanopipe

A small, staged language model pipeline built around [nanochat](https://github.com/karpathy/nanochat).
The 13-stage interface and CPU fixture are in place. Stage files currently write contract artifacts;
training and evaluation implementations are tracked in [`docs/todo/`](docs/todo/).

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
The tiny fixture writes `shard_*.parquet`, `tokenizer.pkl`, and nanochat
`model_000000.pt`/`meta_000000.json` checkpoints. Stage stubs pass a real
checkpoint forward without training. `DONE` is
written last after a successful stage. `profiles/tiny.env` uses CPU; `smoke`,
`pass1`, and `target` request CUDA, which also covers ROCm in PyTorch. The
shared stage table is [`stages/stages.yaml`](stages/stages.yaml); the full
interface is in [`docs/plan.md`](docs/plan.md#5a-interfaces-every-stage-shares-set-by-s1-frozen-before-s2s12-start).

`stages/05a-trajectories.bsh` is a side stage that writes teacher trajectories, preference pairs and a
dataset card for stages 06 to 08; see [`data/trajectories/README.md`](data/trajectories/README.md).

Long GPU runs belong only on the approved GPU host after the host safety gate.

## Licence

MIT. See [`NOTICE`](NOTICE) and `THIRD_PARTY.md` for source licences.
