---
name: nanopipe-agent-rl
type: dag
default: run
---

# 10-agent-rl lifecycle

## Tasks

### source
Effects: read, write, exec, net
Band: unmeasured

```bash
set -eu
mkdir -p .shapeware
impl=${IMPL:-$(git rev-parse --show-toplevel 2>/dev/null || true)}
if [ ! -f "$impl/stages/10-agent-rl.bsh" ]; then
  impl="$PWD/.shapeware/source"
  [ -d "$impl/.git" ] || { [ "${NANOPIPE_OFFLINE:-}" != 1 ] || [ -d "${NANOPIPE_REPOSITORY:-}" ] || { echo "NANOPIPE_OFFLINE=1: need a local source mirror" >&2; exit 2; }; git clone "${NANOPIPE_REPOSITORY:-https://github.com/dhnt/nanopipe.git}" "$impl"; }
  git -C "$impl" checkout --detach 6b2405b2a6b9bf1bf130dd8091427a24e4c44ae0
fi
pin=92d63d4e8bb4df75c3b71618f31ddde2378b2bcd
if [ ! -d "$impl/third_party/nanochat" ]; then
  mkdir -p "$impl/third_party"
  { [ "${NANOPIPE_OFFLINE:-}" != 1 ] || [ -d "${NANOCHAT_REPOSITORY:-}" ] || { echo "NANOPIPE_OFFLINE=1: need a local source mirror" >&2; exit 2; }; git clone "${NANOCHAT_REPOSITORY:-https://github.com/karpathy/nanochat.git}" "$impl/third_party/nanochat"; }
  git -C "$impl/third_party/nanochat" checkout --detach "$pin"
fi
test "$(git -C "$impl/third_party/nanochat" rev-parse HEAD)" = "$pin"
(cd "$impl" && pwd) > .shapeware/impl
```

### build
Effects: read, write, exec
Band: unmeasured

```bash
cd "${IMPL:-$(cat .shapeware/impl)}" && python3 -m compileall -q src/nanopipe
```

### install
Effects: read, write, exec
Band: unmeasured

```bash
set -eu
cd "${IMPL:-$(cat .shapeware/impl)}"
case "$(uname -s)" in
  Linux) uv sync --offline --extra cpu --extra test ;;
  *) uv sync --offline --extra test ;;
esac
```

### test
Effects: read, write, exec
Band: unmeasured

```bash
cd "${IMPL:-$(cat .shapeware/impl)}" && OMP_NUM_THREADS=1 DEVICE=cpu PATH="$PWD/.venv/bin:$PATH" .venv/bin/python -m pytest -q tests/test_agent_rl.py
```

### run
Effects: read, write, exec
Band: unmeasured

```bash
set -eu
cd "${IMPL:-$(cat .shapeware/impl)}"
export DEVICE=cpu OMP_NUM_THREADS=1 PATH="$PWD/.venv/bin:$PATH" NANOPIPE_HOME="$(mktemp -d)"
echo "$NANOPIPE_HOME"
./nanopipe fixture --profile tiny
./nanopipe run agent-rl --profile tiny
```

### check
Effects: read, exec
Band: unmeasured

```bash
set -eu
bashy conform spec check .
top=$(git rev-parse --show-toplevel 2>/dev/null || true)
if [ -n "$top" ] && [ -f "$top/shapeware/index.bsh" ]; then
  (cd "$top" && bashy --bashsharp shapeware/index.bsh check)
fi
```

### cert
Effects: read, write, exec
Band: unmeasured

```bash
set -eu
mkdir -p .shapeware/evidence
sh gate.sh cert > .shapeware/evidence/cert.json
cat .shapeware/evidence/cert.json
```

### mutate
Five mutants on the tiny fixture, plus one baseline run.
Effects: read, write, exec
Band: unmeasured

```bash
set -eu
mkdir -p .shapeware/evidence
sh gate.sh mutate > .shapeware/evidence/mutate.json
cat .shapeware/evidence/mutate.json
```

### alone
Effects: read, write, exec, net, destroy
Band: unmeasured

```bash
set -eu
isolated=$(mktemp -d)
trap 'rm -rf "$isolated"' EXIT
cp -R examples CONTRACT.md SKILL.md dag.md features.yaml contract.bsh check_outputs.py gate.sh "$isolated/"
cd "$isolated"
unset IMPL
for target in source install build check test; do
  bashy dag -f dag.md "$target"
done
```
