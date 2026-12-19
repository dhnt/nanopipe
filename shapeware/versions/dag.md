---
name: nanopipe-versions
type: dag
default: test
---
# versions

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
test -x versions-probe
```

### run
Effects: read, write, exec
Band: unmeasured

```bash
export PATH="$PWD:$PWD/../..:$PATH"
versions-probe --json
```
