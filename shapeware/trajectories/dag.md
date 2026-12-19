---
name: nanopipe-trajectories
type: dag
default: run
---
# trajectories lifecycle

Run from this surface folder. Source records the containing repository, or clones
the reference when this folder stands alone. For builds, provide a prepared CPU
environment and cached pinned nanochat checkout; offline build never downloads
weights. The run target uses an isolated tiny fixture and prints its observation.

## Tasks

### source
Effects: read, write, exec, net
Band: unmeasured

```bash
mkdir -p .shapeware
if [ -f ../../nanopipe ] && [ -d ../../src/nanopipe ]; then
  (cd ../.. && pwd) > .shapeware/impl
else
  test -d .shapeware/repository/.git || { [ "${NANOPIPE_OFFLINE:-}" != 1 ] || { echo "NANOPIPE_OFFLINE=1: need a local source mirror" >&2; exit 2; }; git clone https://github.com/dhnt/nanopipe .shapeware/repository; }
  git -C .shapeware/repository checkout --detach 6b2405b2a6b9bf1bf130dd8091427a24e4c44ae0
  (cd .shapeware/repository && pwd) > .shapeware/impl
fi
```

### build
Effects: read, write, exec
Band: unmeasured

```bash
impl=${IMPL:-$(cat .shapeware/impl)}
cd "$impl"
uv sync --offline --extra test
PYTHONPATH="$impl/src" .venv/bin/python -c 'from nanopipe.source import ensure_source; ensure_source()'
```

### test
Effects: read, write, exec
Band: unmeasured

```bash
impl=${IMPL:-$(cat .shapeware/impl)}
export IMPL="$impl" PYTHONPATH="$impl/src" PATH="$PWD:$impl/.venv/bin:$impl:$PATH"
bashy conform run CONTRACT.md --dir "$PWD" --timeout 90s
```

### install
Effects: read, exec
Band: unmeasured

```bash
impl=${IMPL:-$(cat .shapeware/impl)}
test -x "$impl/nanopipe"
test -x "$impl/.venv/bin/python"
printf '%s\n' 'Use the repository launcher; no global installation required.'
```

### run
Effects: read, write, exec
Band: unmeasured

```bash
impl=${IMPL:-$(cat .shapeware/impl)}
export IMPL="$impl" PYTHONPATH="$impl/src" PATH="$PWD:$impl/.venv/bin:$impl:$PATH"
trajectories-probe success --example examples/tiny.json --tasks examples/tasks.jsonl --json
```
