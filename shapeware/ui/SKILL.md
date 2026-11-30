---
name: nanopipe-ui
description: Observe the loopback pipeline console, its accessible stage inventory and CLI parity on the tiny CPU profile.
metadata:
  type: shapeware
  implementation: https://github.com/dhnt/nanopipe
  shapeware: "0.1"
---
# Nanopipe UI surface

Run `bashy conform spec check shapeware/ui`, then the assertions in [CONTRACT.md](CONTRACT.md). The observer invokes the public CLI on PATH with `PIPELINE=minimal`, renders the actual page script in a small DOM harness, and checks the field/action parity table in [docs/ui.md](../../docs/ui.md). It uses a fresh local run home and never starts training or a GPU job. The live server and app tile are checked separately with `nanopipe ui` and `nanopipe ui --stop`.

## Superseding an assertion

Starting with the next supersession, the nanopipe conductor uses
`conform resolve`. Propose the replacement with a `Supersedes: <OLD>` line.
After the spec owner gives an explicit ruling, run this from the repository root
with the actual assertion IDs, the approver's role, the verbatim ruling, and its date.

```sh
conform resolve shapeware/ui/CONTRACT.md NEW --supersede OLD \
  --by owner --ruling 'verbatim owner ruling' --date YYYY-MM-DD
```

For a partial supersession, declare `Supersedes: <OLD> [field,...]` and add
`--part field,... --restated-as ID` to the command. It preserves the old
assertion verbatim in the retired section and records its SHA-256.
Run `conform spec check shapeware/ui`, then verify the active assertions from
the repository root with the worktree's CPU and test dependencies installed.

```sh
BASHY_HINTS=off IMPL="$PWD" conform spec check shapeware/ui --run \
  --dir "$PWD/shapeware/ui" --path "$PWD/shapeware/ui:$PWD:$PWD/.venv/bin"
```

A [test fixture](../../tests/fixtures/conform-supersession/CONTRACT.md)
demonstrates the resolution on a temporary copy.
