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
