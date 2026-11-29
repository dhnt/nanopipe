---
name: nanopipe
description: Stage pipeline contract
type: dag
default: release
---
# nanopipe pipeline

## Tasks

### source
Fetch pinned nanochat source.
Generates: third_party/nanochat/nanochat/gpt.py
Effects: net, read, write

```bash
./nanopipe source
```

### eval
Stage 00: eval.
Generates: .nanopipe/runs/tiny/00-eval/DONE
Effects: read, write

```bash
./nanopipe run eval --profile "${PROFILE:-tiny}"
```

### data
Stage 01: data.
Generates: .nanopipe/runs/tiny/01-data/DONE
Effects: read, write

```bash
./nanopipe run data --profile "${PROFILE:-tiny}"
```

### tokenizer
Stage 02: tokenizer.
Requires: data
Generates: .nanopipe/runs/tiny/02-tokenizer/DONE
Effects: read, write

```bash
./nanopipe run tokenizer --profile "${PROFILE:-tiny}"
```

### pretrain
Stage 03: pretrain.
Requires: data, tokenizer, source
Generates: .nanopipe/runs/tiny/03-pretrain/DONE
Effects: read, write

```bash
./nanopipe run pretrain --profile "${PROFILE:-tiny}"
```

### midtrain
Stage 04: midtrain.
Requires: pretrain
Generates: .nanopipe/runs/tiny/04-midtrain/DONE
Effects: read, write

```bash
./nanopipe run midtrain --profile "${PROFILE:-tiny}"
```

### longctx
Stage 05: longctx.
Requires: midtrain
Generates: .nanopipe/runs/tiny/05-longctx/DONE
Effects: read, write

```bash
./nanopipe run longctx --profile "${PROFILE:-tiny}"
```

### trajectories
Stage 05a: teacher trajectories for sft, rm and dpo (side stage, no checkpoint).
Requires: tokenizer, source
Generates: .nanopipe/runs/tiny/05a-trajectories/DONE
Effects: net, read, write

```bash
bashy --bashsharp stages/05a-trajectories.bsh --profile "${PROFILE:-tiny}"
```

### sft
Stage 06: sft.
Requires: longctx
Generates: .nanopipe/runs/tiny/06-sft/DONE
Effects: read, write

```bash
./nanopipe run sft --profile "${PROFILE:-tiny}"
```

### rm
Stage 07: rm. Bradley-Terry reward model on the SFT backbone; see docs/rm-interface.md.
Requires: sft
Generates: .nanopipe/runs/tiny/07-rm/DONE
Generates: .nanopipe/runs/tiny/07-rm/reward/head.pt
Effects: read, write

```bash
./nanopipe run rm --profile "${PROFILE:-tiny}"
```

### dpo
Stage 08: dpo.
Requires: rm
Generates: .nanopipe/runs/tiny/08-dpo/DONE
Effects: read, write

```bash
./nanopipe run dpo --profile "${PROFILE:-tiny}"
```

### rlvr
Stage 09: rlvr.
Requires: dpo
Generates: .nanopipe/runs/tiny/09-rlvr/DONE
Effects: read, write

```bash
./nanopipe run rlvr --profile "${PROFILE:-tiny}"
```

### agent-rl
Stage 10: agent-rl.
Requires: rlvr
Generates: .nanopipe/runs/tiny/10-agent-rl/DONE
Effects: read, write

```bash
./nanopipe run agent-rl --profile "${PROFILE:-tiny}"
```

### distill
Stage 11: distill.
Requires: agent-rl
Generates: .nanopipe/runs/tiny/11-distill/DONE
Effects: read, write

```bash
./nanopipe run distill --profile "${PROFILE:-tiny}"
```

### release
Stage 12: release.
Requires: distill
Generates: .nanopipe/runs/tiny/12-release/DONE
Effects: read, write

```bash
./nanopipe run release --profile "${PROFILE:-tiny}"
```
