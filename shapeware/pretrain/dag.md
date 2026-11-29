---
name: pretrain
description: Stage 03 pretrain surface lifecycle
type: dag
---
# pretrain surface

## Tasks

### source
Fetch the pinned nanochat source.
Effects: net, read, write
Band: unmeasured

```bash
./nanopipe source
```

### build
Install the CPU and test dependencies.
Effects: net, read, write
Band: unmeasured

```bash
uv sync --extra cpu --extra test
```

### test
Run the pretrain stage unit tests on the tiny profile.
Effects: read, write
Band: unmeasured

```bash
uv run --no-sync python -m pytest tests/test_pretrain.py -q
```

### install
Provision the tiny seed fixture inputs.
Effects: read, write
Band: unmeasured

```bash
./nanopipe fixture --profile tiny
```

### run
Run the pretrain stage on the tiny profile.
Effects: read, write
Band: unmeasured

```bash
./nanopipe run pretrain --profile tiny
```
