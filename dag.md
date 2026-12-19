---
name: nanopipe
description: Stage pipeline contract
type: dag
default: chain
---
# nanopipe pipeline

## Tasks

### chain
Run the effective selection from `PIPELINE` or `STAGES`, with inputs resolved by the Bash# runner.
Effects: read, write

```bash
./nanopipe chain --profile "${PROFILE:-tiny}"
```

### source
Fetch pinned nanochat source.
Effects: net, read, write

```bash
./nanopipe source
```

### eval
Stage 00: eval.
Effects: read, write

```bash
./nanopipe run eval --profile "${PROFILE:-tiny}"
```

### data
Stage 01: data.
Effects: read, write

```bash
./nanopipe run data --profile "${PROFILE:-tiny}"
```

### tokenizer
Stage 02: tokenizer.
Requires: data
Effects: read, write

```bash
./nanopipe run tokenizer --profile "${PROFILE:-tiny}"
```

### pretrain
Stage 03: pretrain.
Requires: data, tokenizer, source
Effects: read, write

```bash
./nanopipe run pretrain --profile "${PROFILE:-tiny}"
```

### midtrain
Stage 04: midtrain.
Requires: pretrain
Effects: read, write

```bash
./nanopipe run midtrain --profile "${PROFILE:-tiny}"
```

### longctx
Stage 05: longctx.
Requires: midtrain
Effects: read, write

```bash
./nanopipe run longctx --profile "${PROFILE:-tiny}"
```

### trajectories
Stage 05a: teacher trajectories for sft, rm and dpo (side stage, no checkpoint).
Requires: tokenizer, source
Effects: net, read, write

```bash
bashy --bashsharp stages/05a-trajectories.bsh --profile "${PROFILE:-tiny}"
```

### sft
Stage 06: sft.
Requires: longctx
Effects: read, write

```bash
./nanopipe run sft --profile "${PROFILE:-tiny}"
```

### rm
Stage 07: rm. Bradley-Terry reward model on the SFT backbone; see docs/rm-interface.md.
Requires: sft
Effects: read, write

```bash
./nanopipe run rm --profile "${PROFILE:-tiny}"
```

### dpo
Stage 08: dpo.
Requires: rm
Effects: read, write

```bash
./nanopipe run dpo --profile "${PROFILE:-tiny}"
```

### rlvr
Stage 09: rlvr.
Requires: dpo
Effects: read, write

```bash
./nanopipe run rlvr --profile "${PROFILE:-tiny}"
```

### agent-rl
Stage 10: agent-rl.
Requires: rlvr
Effects: read, write

```bash
./nanopipe run agent-rl --profile "${PROFILE:-tiny}"
```

### distill
Stage 11: distill.
Requires: agent-rl
Effects: read, write

```bash
./nanopipe run distill --profile "${PROFILE:-tiny}"
```

### release
Stage 12: release.
Requires: distill
Effects: read, write

```bash
./nanopipe run release --profile "${PROFILE:-tiny}"
```

### scheduled-increment
Ingest a local inbox and start a ready increment through the existing control service.
Effects: read, write, exec

```bash
export NANOPIPE_OFFLINE=1
./nanopipe tick "${INCR_INBOX:?set INCR_INBOX to a local feedback directory}" --profile "${PROFILE:-tiny}" --json
```
