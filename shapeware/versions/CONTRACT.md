# versions contract

Expected JSON objects are closed.

### F-01
List a fresh home without inventing an active checkpoint. The probe isolates NANOPIPE_HOME and reports the CLI result.
```console
$ versions-probe --json
{"champion":null,"versions":[],"training":null,"events":[]}
```
exit: 0
