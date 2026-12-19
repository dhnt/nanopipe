---
name: nanopipe-release
description: Stage 12 lifecycle and local server.
type: dag
default: run
---

## Tasks

### source
Use the containing nanopipe checkout, else clone its certified commit and record its path in `.shapeware/impl`.
Effects: read, write, exec, net
Band: unmeasured
```bash
mkdir -p .shapeware; if test -f ../../nanopipe; then printf '%s\n' "$(cd ../.. && pwd)" > .shapeware/impl; else { [ "${NANOPIPE_OFFLINE:-}" != 1 ] || { echo "NANOPIPE_OFFLINE=1: need a local source mirror" >&2; exit 2; }; git clone https://github.com/dhnt/nanopipe.git .shapeware/source; } && git -C .shapeware/source checkout 6b2405b2a6b9bf1bf130dd8091427a24e4c44ae0 && printf '%s\n' "$(pwd)/.shapeware/source" > .shapeware/impl; fi
```

### build
Prepare the implementation's documented Python dependencies and pinned nanochat source.
Effects: read, write, exec, net
Band: unmeasured
```bash
if [ "${NANOPIPE_OFFLINE:-}" = 1 ]; then export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never; fi
cd "${IMPL:-$(cat .shapeware/impl)}" && uv sync --extra cpu && ./nanopipe source
```

### test
Run stage 12 tiny CPU tests.
Effects: read, write, exec, net
Band: unmeasured
```bash
cd "${IMPL:-$(cat .shapeware/impl)}" && .venv/bin/python -m pytest -q tests/test_release.py
```

### install
Use the repository launcher after build.
Effects: read, exec
Band: unmeasured
```bash
cd "${IMPL:-$(cat .shapeware/impl)}" && test -x ./nanopipe
```

### run
Run on tiny CPU input.
Effects: read, write, exec, net
Band: unmeasured
```bash
cd "${IMPL:-$(cat .shapeware/impl)}" && ./nanopipe fixture --profile tiny && ./nanopipe run distill --profile tiny && ./nanopipe run release --profile tiny
```

### serve
Start the tiny-profile loopback service on the configured port.
Effects: read, write, exec, net
Band: unmeasured
```bash
cd "${IMPL:-$(cat .shapeware/impl)}" && ./nanopipe serve --profile tiny --port "${PORT:-8765}"
```

### stop
Stop the tiny-profile server.
Effects: read, write, exec, net
Band: unmeasured
```bash
cd "${IMPL:-$(cat .shapeware/impl)}" && ./nanopipe stop --profile tiny
```
