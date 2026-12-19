# Local feedback inbox

Run `./nanopipe ingest ./inbox --profile tiny`. Publish UTF-8 `*.jsonl` files
by renaming them into the inbox when complete. Nanopipe scans regular files in
name order, skips symlinks and leaves the inbox untouched. Each line contains
one record, for example

```jsonl
{"prompt":"Name a shell builtin.","answer":"echo","licence":"MIT","label_source":"human"}
{"prompt":"Print a newline.","chosen":"echo","rejected":"true","licence":"MIT","source":"lab","label_source":"human"}
{"messages":[{"role":"user","content":"Name a directory separator."},{"role":"assistant","content":"/"}],"licence":"MIT","split":"heldout","label_source":"human"}
```

Supply distinct prompts for training and recent evaluation. Mark recent cases
with `split=heldout` before ingestion. Other rows default to `train`.
Messages may start with a system instruction and must alternate user and
assistant text, ending with the assistant. The preferred completion also
becomes the supervised target. The source defaults to the file name and
label_source to `unspecified`. Use MIT, Apache-2.0, BSD-2-Clause or BSD-3-Clause
in `licence` or `license`.

Each published generation in `$NANOPIPE_HOME/ingest/<profile>/` contains
`rows.jsonl` and a numbered `manifest.json` with the shard SHA-256 and counts.
Per-row provenance records the source, licence, file, line and input digest.
Unchanged rows are skipped. No new accepted rows means a null generation.
Writers serialize on a per-profile lock and readers check the shard digest.

MinHash checks prompts against earlier rows and evaluation references,
including the local evaluation decontamination file when present. Repeated
prompts can be refused even when the answer changes. Rejection logs record
the line number, digest and reason without copying rejected text. Reasons
include invalid input, licence, PII, eval and duplicate. PII detection covers
email, common telephone and US Social Security number patterns. Remove
sensitive content before submission, since filters cannot recognize all PII.
