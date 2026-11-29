# UI surface evidence

The CPU tiny profile is the only training venue used. The UI observer itself creates only temporary run-state records and never runs a model. It uses the public CLI and renders the actual inline page script with `tests/ui_dom.cjs`.

Reproduce from the repository root after installing the CPU and test extras:

```sh
BASHY_HINTS=off bashy conform spec check shapeware/ui
IMPL="$PWD" PATH="$PWD/shapeware/ui:$PATH" BASHY_HINTS=off bashy conform cert --contract shapeware/ui/CONTRACT.md --reference-cmd "$PWD/nanopipe" --candidate-cmd "$PWD/nanopipe" --bin nanopipe --runs 3 --dir shapeware/ui --timeout 90s --out shapeware/ui/evidence/cert.json
IMPL="$PWD" BASHY_HINTS=off bashy conform mutate shapeware/ui/CONTRACT.md --dir shapeware/ui --path "$PWD:$PWD/shapeware/ui" --timeout 90s --json > shapeware/ui/evidence/mutate.json
```

The sealed certification passed with three reference runs and no noisy assertions. Mutation killed 21 of 21. A live minimal chain on the tiny CPU profile showed `data`, `tokenizer` and `pretrain` move through `running` to `done` in `/api/state`. `nanopipe ui` registered the bashy tile; `ui --stop` removed the tile and closed the loopback port. That check is local operational evidence and does not leave a running server.
