# Supersession fixture

Copy this file to a temporary directory before running the demonstration.
The current implementation emits `ready`, so the old expectation conflicts
with its passing replacement.

```sh
conform run CONTRACT.md
conform resolve CONTRACT.md DEMO-02 --supersede DEMO-01 \
  --by owner --ruling 'The status text is ready.' --date 2026-11-30
conform run CONTRACT.md
```

The first run reports a conflict. The second runs only DEMO-02, which passes.
The ruling above is synthetic and applies only to this fixture.

### DEMO-01

The original status text is `waiting`.

```console
$ printf '%s\n' ready
waiting
```
exit: 0

### DEMO-02

Supersedes: DEMO-01

The replacement status text is `ready`.

```console
$ printf '%s\n' ready
ready
```
exit: 0
