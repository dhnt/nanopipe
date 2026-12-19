---
name: tokenizer
description: Stage 02 tokenizer surface lifecycle
type: dag
---
# tokenizer surface

## Tasks

### source
Fetch the pinned nanochat source.
Effects: net, read, write
Band: unmeasured

```bash
[ -x ./nanopipe ] || cd "${IMPL:-../..}" || exit 2
./nanopipe source
```

### build
Install the CPU and test dependencies.
Effects: net, read, write
Band: unmeasured

```bash
[ -x ./nanopipe ] || cd "${IMPL:-../..}" || exit 2
if [ "${NANOPIPE_OFFLINE:-}" = 1 ]; then export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never; fi
uv sync --extra cpu --extra test
```

### test
Run the tokenizer stage unit tests on the tiny profile.
Effects: read, write
Band: unmeasured

```bash
[ -x ./nanopipe ] || cd "${IMPL:-../..}" || exit 2
if [ "${NANOPIPE_OFFLINE:-}" = 1 ]; then export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never; fi
uv run --no-sync python -m pytest tests/test_data.py -q
```

### install
Provision the tiny seed fixture inputs.
Effects: read, write
Band: unmeasured

```bash
[ -x ./nanopipe ] || cd "${IMPL:-../..}" || exit 2
./nanopipe fixture --profile tiny
```

### run
Run the tokenizer stage on the tiny profile.
Effects: read, write
Band: unmeasured

```bash
[ -x ./nanopipe ] || cd "${IMPL:-../..}" || exit 2
./nanopipe run tokenizer --profile tiny
```
