# Extend the pipeline

The profile controls model size. `PIPELINE` controls the selected stage set (`minimal`, `chat`, `aligned`, `reasoning`, `full`). `STAGES=data,tokenizer,pretrain,sft` replaces the rung. Names must follow the `order` values in `stages/stages.yaml`.

To add a stage, write a Bash# stage file and add one registry entry to `stages/stages.yaml`. Give it a unique `name`, `order`, output directory `number`, `kind`, `consumes`, `produces`, `file`, and `implementations`. A checkpoint stage consumes `checkpoint` to read the nearest selected earlier checkpoint; the first such stage can instead use `INIT_FROM`. Add its name to a rung in `stages/pipelines.yaml` only if it belongs in that preset. No core runner edit is needed.

An implementation is another Bash# stage file registered under `implementations`. Select it with the stage's uppercase name and `_IMPL`, replacing dashes with underscores, for example `RLVR_IMPL=default`. The chosen name is recorded in `metrics.json` under `metrics.impl`.

Run `PIPELINE=chat ./nanopipe stages --json` to inspect resolved inputs. Use `./nanopipe chain --profile tiny` to run the selection. To skip a stage, set `STAGES` explicitly. To resume one checkpoint stage, use `STAGES=sft INIT_FROM=/path/to/runs/tiny/03-pretrain ./nanopipe run sft --profile tiny`; the run must be complete and its tokenizer and model configuration must match the current profile.
