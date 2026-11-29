# Distill contract

## Rules

Assertions run in order with one fresh HOME, the repository as working directory, and the tiny CPU profile. Plain console text and exit status are exact. Metric values, timestamps, paths, and model quality are open values; the required key sets are closed. `--profile tiny` selects the checked-in CPU profile. Missing input is reported on stderr, with empty stdout and exit 2. Stage 11 requires both stage 09 and stage 10 `DONE` markers before it runs. A successful run writes `DONE`, `metrics.json`, `log.txt`, and checkpoint model and metadata. The recorded method and losses are open metric values. The fixture provides tiny input checkpoints, not quality evidence.

## Assertions

### D-01
Refuse a run with no input.
```console
$ sh examples/probe.sh refuse
refused exit=2 stderr=nonempty stdout=empty
```
exit: 0

### D-02
Create the tiny fixture.
```console
$ sh examples/probe.sh prepare
prepared
```
exit: 0

### D-03
Enforce predecessor order even when checkpoints remain.
```console
$ sh examples/probe.sh order
prior stage required exit=2
```
exit: 0

### D-04
Run consolidation and inspect structure.
```console
$ sh examples/probe.sh run
distill structure valid
```
exit: 0
