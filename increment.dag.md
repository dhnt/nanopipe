---
name: nanopipe-increment
type: dag
default: scheduled-increment
---
# Periodic local feedback

## Tasks

### scheduled-increment
Ingest a local inbox and start a ready increment through the existing control service.
Effects: read, write, exec

```bash
export NANOPIPE_OFFLINE=1
./nanopipe tick "${INCR_INBOX:?set INCR_INBOX to a local feedback directory}" --profile "${PROFILE:-tiny}" --json
```
