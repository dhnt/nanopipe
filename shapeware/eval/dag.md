---
name: eval
description: Lifecycle and gate targets for the nanopipe eval surface (stage 00, evaluate any checkpoint). Use to resolve, build, test, install, run or certify the eval surface.
type: dag
default: test
---

# eval: lifecycle

Every step is exact and non-interactive. Run one from this folder with `bashy dag -f dag.md <step>`; without bashy, read the step's code block. `$BASHY` is set by `bashy dag`. Everything here runs on the CPU with the `tiny` profile, in seconds; no step uses a GPU or the larger profiles.

## Tasks

### source
Resolve the implementation: the containing repository when this folder sits in it, else a clone at the certified commit (set `NANOPIPE_REPO` to the repository URL). Records the path in `.shapeware/impl`; later steps read `${IMPL:-$(cat .shapeware/impl)}`.
Effects: read, write, net
Band: unmeasured

```bash
set -eu
mkdir -p .shapeware
top=$(git rev-parse --show-toplevel 2>/dev/null || true)
if [ -n "$top" ] && [ "$top" != "$(pwd -P)" ] && [ -f "$top/shapeware/index.bsh" ]; then
    impl=$top
else
    impl=$(pwd -P)/.shapeware/src
    [ -d "$impl/.git" ] || { [ "${NANOPIPE_OFFLINE:-}" != 1 ] || [ -d "${NANOPIPE_REPO:-}" ] || { echo "NANOPIPE_OFFLINE=1: need a local source mirror" >&2; exit 2; }; git clone -q "${NANOPIPE_REPO:?set NANOPIPE_REPO to the nanopipe repository URL}" "$impl"; }
    git -C "$impl" checkout -q --detach 6b2405b2a6b9bf1bf130dd8091427a24e4c44ae0
fi
printf '%s\n' "$impl" > .shapeware/impl
echo "implementation: $impl"
```

### build
Create the Python environment of the resolved implementation with uv, fetch the pinned nanochat source, and write a `nanopipe` launcher into `.shapeware/bin` so the contract's `nanopipe` commands run this implementation.
Effects: read, write, exec, net
Band: unmeasured

```bash
set -eu
here=$(pwd -P)
impl=${IMPL:-$(cat .shapeware/impl)}
if [ "${NANOPIPE_OFFLINE:-}" = 1 ]; then export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never; fi
(cd "$impl" && uv sync --extra test)
"$impl/nanopipe" source
mkdir -p .shapeware/bin
printf '%s\n' '#!/bin/sh' "exec \"$impl/nanopipe\" \"\$@\"" > .shapeware/bin/nanopipe
chmod +x .shapeware/bin/nanopipe
.shapeware/bin/nanopipe stages
echo "built: $here/.shapeware/bin/nanopipe -> $impl"
```

### test
Run the contract once against the built launcher, with an empty NANOPIPE_HOME, on the CPU with the tiny profile.
Effects: read, write, exec
Band: unmeasured

```bash
sh ./judge.sh test "$(pwd -P)/.shapeware/bin"
```

### install
Nothing is installed outside this folder: the launcher written by `build` is the installed command. Prints where it is.
Effects: read
Band: unmeasured

```bash
set -eu
test -x .shapeware/bin/nanopipe
echo "installed: $(pwd -P)/.shapeware/bin/nanopipe (add that folder to PATH to call nanopipe directly)"
```

### run
Run the nanopipe CLI with `ARGS`, split with shell quoting and never evaluated. Example: `ARGS='run eval --profile tiny'`. Set `NANOPIPE_HOME` to an absolute path first.
Effects: read, write, exec
Band: unmeasured

```bash
set -eu
: "${ARGS:?set ARGS, for example ARGS='run eval --profile tiny'}"
printf '%s' "$ARGS" | xargs "$(pwd -P)/.shapeware/bin/nanopipe"
```

### check
Lint this folder and, in the implementation repository, every surface through the shapeware index. Runs anywhere.
Effects: read, exec
Band: unmeasured

```bash
set -eu
runner=${BASHY:-bashy}
"$runner" conform spec check .
top=$(git rev-parse --show-toplevel 2>/dev/null || true)
if [ -n "$top" ] && [ -f "$top/shapeware/index.bsh" ]; then
    "$runner" --bashsharp "$top/shapeware/index.bsh" check
fi
```

### cert
Certify the built reference in three runs, each with an empty NANOPIPE_HOME. Set CANDIDATE to a command that implements the nanopipe CLI to grade it against this reference. Writes `evidence/eval-cert.json`.
Effects: read, write, exec
Band: unmeasured

```bash
sh ./judge.sh cert "$(pwd -P)/.shapeware/bin" "${CANDIDATE:-}"
```

### mutate
Mutation-test the contract against the built launcher. Budget: 20 default CLI mutants, one contract run each (about 55 s per run on the certification venue: two evaluations of about 22 s each), so about 20 minutes unsharded. With a conform that has `--shards`, set `MUTATE_ARGS='--shards 2 --shard K'` and `MUTATE_TAG=shardK-of-2` and run the shards side by side. Writes `evidence/eval-mutate.log` (or `eval-mutate-<tag>.log`).
Effects: read, write, exec
Band: unmeasured

```bash
sh ./judge.sh mutate "$(pwd -P)/.shapeware/bin"
```
