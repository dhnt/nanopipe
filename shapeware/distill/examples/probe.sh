#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
export NANOPIPE_HOME="$HOME/nanopipe-distill-contract"
cd "$root"
PATH="$PATH:$root"; export PATH
mkdir -p "$HOME"
case "$1" in
  refuse)
    rm -rf "$NANOPIPE_HOME"
    set +e
    nanopipe run distill --profile tiny >"$HOME/distill-out" 2>"$HOME/distill-err"
    code=$?
    set -e
    test "$code" -eq 2
    test ! -s "$HOME/distill-out"
    test -s "$HOME/distill-err"
    echo 'refused exit=2 stderr=nonempty stdout=empty'
    ;;
  prepare)
    nanopipe fixture --profile tiny >/dev/null 2>&1
    rm -f "$NANOPIPE_HOME/runs/tiny/11-distill/DONE"
    echo prepared
    ;;
  order)
    rm -f "$NANOPIPE_HOME/runs/tiny/10-agent-rl/DONE"
    set +e
    nanopipe run distill --profile tiny >"$HOME/distill-out" 2>"$HOME/distill-err"
    code=$?
    set -e
    test "$code" -eq 2
    test ! -e "$NANOPIPE_HOME/runs/tiny/11-distill/DONE"
    echo 'prior stage required exit=2'
    nanopipe fixture --profile tiny >/dev/null 2>&1
    ;;
  run)
    nanopipe run distill --profile tiny >/dev/null 2>&1
    "$root/.venv/bin/python" "$root/shapeware/distill/checks/inspect.py" "$NANOPIPE_HOME/runs/tiny/11-distill"
    ;;
esac
