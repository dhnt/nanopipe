# Release contract

## Rules

Assertions run in order with one fresh HOME, the repository as working directory, and the tiny CPU profile. Plain console text and exit status are exact. Metric values, timestamps, paths, and model quality are open values; the required key sets are closed. `--profile tiny` selects the checked-in CPU profile. `serve --port` chooses a loopback port; `stop --profile` stops only that profile's recorded server. Missing input or a repeated stop reports on stderr with exit 2. Release requires stage 11 `DONE`. It writes `DONE`, `metrics.json`, `log.txt`, checkpoint files, safetensors, config, refusal data and GGUF status. GGUF is a recorded known gap: `converted` is false, status is `known_gap`, reasons are nonempty. Serve returns a JSON object with `url`, `pid`, `host`, `port`, `profile`; its `/health` returns status `ok` and destructive chat input receives a refusal. Stop removes the server state file. This service's repeated stop exits 2, a known behavior for owner review.

## Assertions

### R-01
Refuse without input.
```console
$ sh examples/probe.sh refuse
refused exit=2 stderr=nonempty stdout=empty
```
exit: 0

### R-02
Create tiny fixture, remove the upstream completion marker.
```console
$ sh examples/probe.sh prepare
prepared
```
exit: 0

### R-03
Enforce stage order.
```console
$ sh examples/probe.sh order
distill required exit=2
```
exit: 0

### R-04
Produce and inspect the release artifacts.
```console
$ sh examples/probe.sh run
release structure and GGUF gap valid
```
exit: 0

### R-05
Serve, query, stop, and check repeated stop.
```console
$ sh examples/probe.sh serve
serve health refusal stop and repeat-stop valid
```
exit: 0
