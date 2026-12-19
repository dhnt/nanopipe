---
name: nanopipe-ingest
type: dag
default: test
---
# ingest

## Tasks

### source
Effects: read, exec
Band: unmeasured

```bash
test -x ../../nanopipe
```

### build
Effects: read, exec
Band: unmeasured

```bash
test -x ../../.venv/bin/python
```

### test
Effects: read, write, exec
Band: unmeasured

```bash
export PATH="$PWD:$PWD/../..:$PATH"
bashy conform run CONTRACT.md --dir "$PWD" --timeout 90s
```

### install
Effects: read, exec
Band: unmeasured

```bash
test -x ingest-probe
```

### run
Effects: read, write, exec
Band: unmeasured

```bash
export PATH="$PWD:$PWD/../..:$PATH"
ingest-probe --json
```
