#!/bin/sh
# Run from this surface folder with IMPL pointing at a prepared checkout.
set -eu
impl=$(cd "${IMPL:-$(cat .shapeware/impl)}" && pwd)
export PATH="$impl/.venv/bin:$impl:$PATH" OMP_NUM_THREADS=1 DEVICE=cpu AGENT_RL_SANDBOX=local RM_JUDGE_BACKEND=rubric
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
export NANOPIPE_HOME="$scratch/seed"
"$impl/nanopipe" fixture --profile tiny >/dev/null
runs="$NANOPIPE_HOME/runs/tiny"
rm -rf "$runs/10-agent-rl"
mv "$runs/09-rlvr/DONE" "$runs/09-rlvr/DONE.saved"
export NANOPIPE_HOME="$scratch/trial" SEED_HOME="$scratch/seed"
reset='rm -rf "$NANOPIPE_HOME" && cp -R "$SEED_HOME" "$NANOPIPE_HOME"'
case "$1" in
  cert) bashy conform cert --contract CONTRACT.md --reference-cmd "$impl/nanopipe" --candidate-cmd "${CANDIDATE:-$impl/nanopipe}" --bin nanopipe --runs 3 --fresh-home --dir "$PWD" --reset-cmd "$reset" ;;
  mutate) bashy conform mutate CONTRACT.md --fresh-home --dir "$PWD" --reset-cmd "$reset" --json ;;
  *) exit 2 ;;
esac
