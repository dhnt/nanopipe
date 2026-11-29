# 07-rm on the tiny CPU profile

Fit a Bradley–Terry reward model to preference pairs, publish its scoring head and backbone, and carry the policy checkpoint forward.

## Rules

`--profile tiny` selects the CPU settings in profiles/tiny.env. The fixture
supplies the tokenizer and checkpoint inputs under NANOPIPE_HOME. Assertions
share a private copy. Initially runs/tiny/06-sft/ has its checkpoint but
its DONE marker is parked as DONE.saved, and the 07-rm output is absent.
A missing marker produces a diagnostic on stderr and exit 2. Restoring that
same marker admits the run. Success returns 0.

Success console text is open because library diagnostics vary. In refusal
text, `...` matches the run-specific path. The metrics.json envelope is
closed to preserve the pipeline record format. examples/layout.json lists
its exact keys, the required stage metric keys and all required nonempty files
relative to runs/tiny/07-rm/. Additional stage metrics and files are open.
Metric values are open. Stage, predecessor, CPU and tiny identify this run.

### F-01
Missing predecessor completion.

```console
$ nanopipe run rm --profile tiny
nanopipe: rm: missing input DONE: ...
```
exit: 2

### F-02
Train after predecessor completion.

```console
$ test ! -e "$NANOPIPE_HOME/runs/tiny/07-rm/DONE"
$ mv "$NANOPIPE_HOME/runs/tiny/06-sft/DONE.saved" "$NANOPIPE_HOME/runs/tiny/06-sft/DONE"
$ nanopipe run rm --profile tiny
```
exit: 0

### F-03
Read the new outputs.

```console
$ python3 check_outputs.py examples/layout.json
complete
```
exit: 0
