# Stage 01 source inputs

The tiny run reads the S1 parquet fixture and the three reviewed quickstart
excerpts in this directory. Its first run snapshots the fixture rows in its
run directory so reruns can replace the final mix reproducibly.

Smoke reads the FineWeb-Edu deduplicated training subset in smollm-corpus,
the main GSM8K training split, Stack v2 Python, and the same domain excerpts.
See THIRD_PARTY.md for upstream credits and licences. Stage 01 checks Hub
licence tags at the pinned revisions and uses parquet range reads. To read
Stack v2 directly, the runner needs gated Hub access and an AWS CLI session
with access to the Software Heritage content bucket.

An approved, pre-hydrated Stack v2 cache can be supplied under
`NANOPIPE_HOME/sources/bigcode/the-stack-v2/<full R0 revision>/*.parquet`.
Use rows from that revision with decoded `content` and unchanged upstream
`detected_licenses`, `gha_license_id`, `repo_name`, `revision_id`, `path` and
`blob_id`. Stage 01 checks the per-file licence set and retains provenance
alongside the text. Missing or mixed non-permissive detected licences drop
the entire file. Each source's ordered input digest is computed before text
filtering. The manifest records content digests for the published shards.

The output directory contains `data-card.json` with source revisions, row
and UTF-8 byte totals, and removal counts. The tokenizer metric
`bytes_per_token` divides held-out UTF-8 bytes by ordinary encoded tokens.

The published S2 domain manifest resolves the held-out prompts and solutions
through its verified JSONL task files. If the eval run also supplies
`decontamination.json` with a `texts` array, its references are included.
Only tiny can use a synthetic reference while developing without S2. The
data card records which references were applied.
