#!/bin/sh
# Seed a tiny chain: the fixture's data shards and tokenizer stay, every run
# directory (and with it every fixture checkpoint and DONE marker) goes, so
# each stage has to produce its own output from the previous stage's output.
# Needs `nanopipe` on PATH and NANOPIPE_HOME set to an absolute path.
set -eu
: "${NANOPIPE_HOME:?set NANOPIPE_HOME to an absolute path}"
nanopipe fixture --profile tiny >/dev/null 2>&1
rm -rf "$NANOPIPE_HOME/runs"
echo "seeded tiny: data and tokenizer inputs, no runs"
