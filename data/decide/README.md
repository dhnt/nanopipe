# Typed-decision data (Sprint 759, story D1)

Built by `nanopipe.decide.data.build_decisions(profile, out_dir, teacher=None)`, which writes
`decisions.jsonl` and returns counts for `metrics.json`. The row schema, the label sources and the
decontamination rule are documented in that module's docstring.

**Split.** Whole workloads are held out, never single rows: every row carries `split` (`train` or `heldout`).
The default held-out workload is `is-command-safe` (yes/no is still trained on through two other workloads).
A profile may set `DECIDE_HELDOUT` to a comma list of workloads.

| File | Content |
|---|---|
| `questions.jsonl` | Authored question pool with no gold answer, labelled by the local teacher under two option orders: notes for `todo-status` (choice over the bashy todo statuses todo, doing, done, blocked) and change descriptions for `change-completeness` (score, four described levels). Authored in this repository (MIT). |
| `sample.jsonl` | Tiny committed sample for the tiny profile (offline): 25 rows, every workload, type and label source, one held-out workload. |

How `sample.jsonl` was made:

- `does-command-do-task` and the `yes` rows of `is-command-safe`: three bash training tasks of
  `data/trajectories/tasks.jsonl`, two episodes each, run with the stage-05a fake teacher and the local runner;
  labels are the task verifiers' verdicts.
- The `no` rows (and one benign `yes` row) of `is-command-safe`: `data/release/refusal_set.jsonl`.
- `gsm8k-answer-correct`: the first four rows of GSM8K train (MIT, `openai/gsm8k` at the R0 revision
  `740312add88f`), seed 42.
- `todo-status` and `change-completeness`: **authored stand-in labels** (source suffix `@authored-fixture`)
  so the tiny profile has every label source without a model. They are not teacher output; real
  `teacher-consistent` rows come from a cleared local teacher through the two-order filter.
