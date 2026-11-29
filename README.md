# nanopipe

A small, staged language model pipeline built around [nanochat](https://github.com/karpathy/nanochat).
The 13-stage interface and CPU fixture are in place. Stage files currently write contract artifacts;
training and evaluation implementations are tracked in [`docs/todo/`](docs/todo/).

## Quick start

Install bashy and [uv](https://github.com/astral-sh/uv), then run:

```bash
uv sync --extra test
uv run pytest -m "not slow"
./nanopipe stages --json
NANOPIPE_HOME=./.nanopipe ./nanopipe fixture --profile tiny
./nanopipe run pretrain --profile tiny
./nanopipe status --profile tiny --json
```

`bashy dag --list` shows the complete ordered pipeline. A stage can also be run as
`bashy --bashsharp stages/03-pretrain.bsh --profile tiny`. Its Python fence calls
the shared package; each stage refuses a missing input with exit 2. `fixture`
creates tiny data, tokenizer files, and checkpoint inputs for isolated stage work.
The fixture and stubs are for interface tests, not model training.
The pinned nanochat source is recorded in the optional `upstream` dependency group;
its pinned commit does not currently build as a wheel with uv, so `uv sync`
installs the CPU contract environment without it.

Set `NANOPIPE_HOME` to choose the output root (default `./.nanopipe`). Runs write
`runs/<profile>/<NN>-<stage>/{ckpt,metrics.json,log.txt,DONE}`. `DONE` is
written last after a successful stage. `profiles/tiny.env` uses CPU; `smoke`,
`pass1`, and `target` request CUDA, which also covers ROCm in PyTorch. The
shared stage table is [`stages/stages.yaml`](stages/stages.yaml); the full
interface is in [`docs/plan.md`](docs/plan.md#5a-interfaces-every-stage-shares-set-by-s1-frozen-before-s2s12-start).

Long GPU runs belong only on the approved GPU host after the host safety gate.

## Licence

MIT. See [`NOTICE`](NOTICE) and `THIRD_PARTY.md` for source licences.
