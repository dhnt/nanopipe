---
name: nanopipe-ui
type: dag
default: test
---
# UI lifecycle

## Tasks

### source
Effects: read
Band: unmeasured

```bash
pwd
```

### build
Effects: read, exec
Band: unmeasured

```bash
node --version
```

### test
Effects: read, write, exec
Band: unmeasured

```bash
IMPL="$(cd ../.. && pwd)" PATH="$(pwd):$(cd ../.. && pwd):$PATH" bashy conform run CONTRACT.md --dir .
```

### install
Effects: read, exec
Band: unmeasured

```bash
test -x ../../nanopipe
```

### run
Effects: read, write, exec
Band: unmeasured

```bash
IMPL="$(cd ../.. && pwd)" PATH="$(cd ../.. && pwd):$PATH" ./ui-probe inventory --json
```
