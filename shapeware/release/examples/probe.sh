#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
export NANOPIPE_HOME="$HOME/nanopipe-release-contract"
cd "$root"
PATH="$PATH:$root"; export PATH
mkdir -p "$HOME"
case "$1" in
  refuse)
    rm -rf "$NANOPIPE_HOME"
    set +e
    nanopipe run release --profile tiny >"$HOME/release-out" 2>"$HOME/release-err"
    code=$?
    set -e
    test "$code" -eq 2 && test ! -s "$HOME/release-out" && test -s "$HOME/release-err"
    echo 'refused exit=2 stderr=nonempty stdout=empty'
    ;;
  prepare)
    nanopipe fixture --profile tiny >/dev/null 2>&1
    rm -f "$NANOPIPE_HOME/runs/tiny/11-distill/DONE" "$NANOPIPE_HOME/runs/tiny/12-release/DONE"
    echo prepared
    ;;
  order)
    set +e
    nanopipe run release --profile tiny >"$HOME/release-out" 2>"$HOME/release-err"
    code=$?
    set -e
    test "$code" -eq 2 && test ! -e "$NANOPIPE_HOME/runs/tiny/12-release/DONE"
    echo 'distill required exit=2'
    ;;
  run)
    nanopipe run distill --profile tiny >/dev/null 2>&1
    nanopipe run release --profile tiny >/dev/null 2>&1
    "$root/.venv/bin/python" "$root/shapeware/release/checks/inspect.py" "$NANOPIPE_HOME/runs/tiny/12-release"
    ;;
  serve)
    "$root/.venv/bin/python" "$root/shapeware/release/checks/serve.py" "$NANOPIPE_HOME/runs/tiny/12-release"
    ;;
esac
