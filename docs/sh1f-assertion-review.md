# SH1f assertion review

Proposed changes for owner approval. No contract assertion has been edited.

F-03 projects stable fields. The current output adds run-specific fields, uses string stage numbers, omits eval from the default rung, and includes trajectories.

## data F-03

Old command and expected output:

```console
$ env NANOPIPE_HOME="$PWD/.nanopipe" nanopipe status --profile tiny --json
{
  "profile": "tiny",
  "stages": [
    {
      "done": false,
      "name": "eval",
      "number": 0
    },
    {
      "done": true,
      "name": "data",
      "number": 1
    },
    {
      "done": false,
      "name": "tokenizer",
      "number": 2
    },
    {
      "done": false,
      "name": "pretrain",
      "number": 3
    },
    {
      "done": false,
      "name": "midtrain",
      "number": 4
    },
    {
      "done": false,
      "name": "longctx",
      "number": 5
    },
    {
      "done": false,
      "name": "sft",
      "number": 6
    },
    {
      "done": false,
      "name": "rm",
      "number": 7
    },
    {
      "done": false,
      "name": "dpo",
      "number": 8
    },
    {
      "done": false,
      "name": "rlvr",
      "number": 9
    },
    {
      "done": false,
      "name": "agent-rl",
      "number": 10
    },
    {
      "done": false,
      "name": "distill",
      "number": 11
    },
    {
      "done": false,
      "name": "release",
      "number": 12
    }
  ]
}
```

New command and expected output:

```console
$ env NANOPIPE_HOME="$PWD/.nanopipe" nanopipe status --profile tiny --json | jq -c '{profile,stages:[.stages[]|{name,number,done}]}'
{"profile":"tiny","stages":[{"name":"data","number":"01","done":true},{"name":"tokenizer","number":"02","done":false},{"name":"pretrain","number":"03","done":false},{"name":"midtrain","number":"04","done":false},{"name":"longctx","number":"05","done":false},{"name":"trajectories","number":"05a","done":false},{"name":"sft","number":"06","done":false},{"name":"rm","number":"07","done":false},{"name":"dpo","number":"08","done":false},{"name":"rlvr","number":"09","done":false},{"name":"agent-rl","number":"10","done":false},{"name":"distill","number":"11","done":false},{"name":"release","number":"12","done":false}]}
```

## data F-05

Old command and expected output:

```console
$ rm -f .nanopipe/data/tiny/manifest.json
$ env NANOPIPE_HOME="$PWD/.nanopipe" nanopipe run data --profile tiny
nanopipe: ... No such file or directory: ...
```
Old exit: 2.

New command: unchanged. New expected output:

```console
```
New exit: 0.

## tokenizer F-03

Old command and expected output:

```console
$ env NANOPIPE_HOME="$PWD/.nanopipe" nanopipe status --profile tiny --json
{
  "profile": "tiny",
  "stages": [
    {
      "done": false,
      "name": "eval",
      "number": 0
    },
    {
      "done": true,
      "name": "data",
      "number": 1
    },
    {
      "done": true,
      "name": "tokenizer",
      "number": 2
    },
    {
      "done": false,
      "name": "pretrain",
      "number": 3
    },
    {
      "done": false,
      "name": "midtrain",
      "number": 4
    },
    {
      "done": false,
      "name": "longctx",
      "number": 5
    },
    {
      "done": false,
      "name": "sft",
      "number": 6
    },
    {
      "done": false,
      "name": "rm",
      "number": 7
    },
    {
      "done": false,
      "name": "dpo",
      "number": 8
    },
    {
      "done": false,
      "name": "rlvr",
      "number": 9
    },
    {
      "done": false,
      "name": "agent-rl",
      "number": 10
    },
    {
      "done": false,
      "name": "distill",
      "number": 11
    },
    {
      "done": false,
      "name": "release",
      "number": 12
    }
  ]
}
```

New command and expected output:

```console
$ env NANOPIPE_HOME="$PWD/.nanopipe" nanopipe status --profile tiny --json | jq -c '{profile,stages:[.stages[]|{name,number,done}]}'
{"profile":"tiny","stages":[{"name":"data","number":"01","done":true},{"name":"tokenizer","number":"02","done":true},{"name":"pretrain","number":"03","done":false},{"name":"midtrain","number":"04","done":false},{"name":"longctx","number":"05","done":false},{"name":"trajectories","number":"05a","done":false},{"name":"sft","number":"06","done":false},{"name":"rm","number":"07","done":false},{"name":"dpo","number":"08","done":false},{"name":"rlvr","number":"09","done":false},{"name":"agent-rl","number":"10","done":false},{"name":"distill","number":"11","done":false},{"name":"release","number":"12","done":false}]}
```

## tokenizer F-05

Old command and expected output:

```console
$ rm -f .nanopipe/data/tiny/manifest.json
$ env NANOPIPE_HOME="$PWD/.nanopipe" nanopipe run tokenizer --profile tiny
nanopipe: ... No such file or directory: ...
```
Old exit: 2.

New command: unchanged. New expected output:

```console
nanopipe: tokenizer: missing data input
```
New exit: 2.

## pretrain F-03

Old command and expected output:

```console
$ env NANOPIPE_HOME="$PWD/.nanopipe" nanopipe status --profile tiny --json
{
  "profile": "tiny",
  "stages": [
    {
      "done": false,
      "name": "eval",
      "number": 0
    },
    {
      "done": true,
      "name": "data",
      "number": 1
    },
    {
      "done": true,
      "name": "tokenizer",
      "number": 2
    },
    {
      "done": true,
      "name": "pretrain",
      "number": 3
    },
    {
      "done": false,
      "name": "midtrain",
      "number": 4
    },
    {
      "done": false,
      "name": "longctx",
      "number": 5
    },
    {
      "done": false,
      "name": "sft",
      "number": 6
    },
    {
      "done": false,
      "name": "rm",
      "number": 7
    },
    {
      "done": false,
      "name": "dpo",
      "number": 8
    },
    {
      "done": false,
      "name": "rlvr",
      "number": 9
    },
    {
      "done": false,
      "name": "agent-rl",
      "number": 10
    },
    {
      "done": false,
      "name": "distill",
      "number": 11
    },
    {
      "done": false,
      "name": "release",
      "number": 12
    }
  ]
}
```

New command and expected output:

```console
$ env NANOPIPE_HOME="$PWD/.nanopipe" nanopipe status --profile tiny --json | jq -c '{profile,stages:[.stages[]|{name,number,done}]}'
{"profile":"tiny","stages":[{"name":"data","number":"01","done":true},{"name":"tokenizer","number":"02","done":true},{"name":"pretrain","number":"03","done":true},{"name":"midtrain","number":"04","done":false},{"name":"longctx","number":"05","done":false},{"name":"trajectories","number":"05a","done":false},{"name":"sft","number":"06","done":false},{"name":"rm","number":"07","done":false},{"name":"dpo","number":"08","done":false},{"name":"rlvr","number":"09","done":false},{"name":"agent-rl","number":"10","done":false},{"name":"distill","number":"11","done":false},{"name":"release","number":"12","done":false}]}
```
