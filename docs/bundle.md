# Moving Nanopipe offline

Use a trusted checkout on both machines, with the same lockfile, OS, architecture,
Python minor version and uv version. Supply Bashy, Python 3.11+ and uv locally.
A full installation also needs Podman and a local teacher runtime. The transport
directory contains executable code. Checksums detect corruption, but do not
authenticate the sender.

## Prepare on a connected machine

Use a fresh, dedicated uv cache so unrelated packages and private files stay
on the preparation machine. Match the extras to your pipeline and hardware.
This example uses CPU PyTorch and the optional external model loader.

```sh
./nanopipe source
cache=$(mktemp -d)
uv sync --frozen --cache-dir "$cache" --extra cpu --extra hf
./nanopipe bundle create ../kit --cache "$cache" --extra cpu --extra hf \
  --models "$MIRROR" --teacher "$GGUF" --image "$EVAL_IMAGE"
./nanopipe bundle verify ../kit
```

Use a pinned, clean nanochat checkout. The model directory must contain
materialized files including the licence metadata. Supply a local evaluation
image tag for `podman save`. For the tiny synthetic profile, use `--tiny` in
place of the last three flags and omit unused extras at both preparation
steps. Copy the entire kit preserving internal relative symlinks, e.g. via
tar. Absolute symlinks and symlinks outside the uv cache are refused.

## Install on the offline machine

Run from the Nanopipe checkout with a fresh state directory. If your chosen
Python differs from the checkout's default, invoke the module explicitly
with that interpreter.

```sh
export NANOPIPE_OFFLINE=1
export NANOPIPE_HOME="$PWD/.nanopipe"
./nanopipe bundle verify ../kit
./nanopipe bundle install ../kit
# Without an existing venv, this bootstrap entry point also works:
# PYTHONPATH=src python3 -m nanopipe.bundle install ../kit
```

Installation verifies every file, supplies the pinned source under
`third_party/nanochat` if absent and runs `uv sync --offline --frozen`
with a writable temporary copy of the cache. Allow disk space for that
copy and the resulting environment. The kit stays reusable. Installation
places the mirror under `$NANOPIPE_HOME/models`, teacher weights at
`$NANOPIPE_HOME/teacher.gguf` and the saved evaluation image at
`$NANOPIPE_HOME/eval.tar`. Existing assets are protected from overwrite.
Use `--defer-image` when the install environment has no engine, then
run `podman load -i "$NANOPIPE_HOME/eval.tar"` on the evaluation host.

Activate the installed environment before running jobs, especially when
a host exports a bootstrap Python for Bash#.

```sh
. .venv/bin/activate
export BASHPP_PYTHON="$PWD/.venv/bin/python"
```

## Offline acceptance

On a prepared Linux gate host, use a fresh source archive with no environment,
third-party checkout or state. Prepare a matching tiny CPU kit as above. This
example uses a local Python 3.12 image and a kit made with Python 3.12. The
host and image must both support the CPU wheels. The test uses the synthetic
profile, so no teacher, nested container engine or external weights are needed.

```sh
gate=$(mktemp -d)
git archive HEAD | tar xf - -C "$gate"
podman run --rm --pull=never --network none --cpus 4 --memory 6g \
  -v "$gate:/work" -w /work -v "$KIT:/kit:ro" \
  -v "$(command -v uv):/usr/local/bin/uv:ro" \
  -v "$(command -v bashy):/usr/local/bin/bashy:ro" \
  -e NANOPIPE_HOME=/work/state docker.io/library/python:3.12-slim \
  python -u tools/offline-gate.py /kit >"$gate/raw.log" 2>&1
```

Keep the command exit status, raw.log, state/trace and state/versions together.
The script checks that only loopback exists. It trains the chat pipeline, starts
the first increment via the schedule tick, deliberately overshoots the second
update with a high learning rate, trains with preferences on the third update,
then rolls back. Both accepted and rejected candidates use identical limits.
