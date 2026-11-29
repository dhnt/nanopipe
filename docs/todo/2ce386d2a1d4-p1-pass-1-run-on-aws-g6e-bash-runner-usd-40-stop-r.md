---
id: 2ce386d2a1d4
kind: task
title: 'P1: Pass-1 run on AWS g6e (Bash# runner, USD 40 stop) + report'
seq: 29
status: todo
priority: p1
labels:
    - nanopipe
    - cloud
created: 2026-11-29T17:31:31.865133Z
sprint: 750
sprint_id: f4ffc26c-98a7-5e48-b7dc-5f8e06198782
sprint_title: 'nanopipe: small frontier-shaped LLM pipeline in Bash#'
---

Owner decision (2026-11-29): run pass 1 on AWS. Budget: the standing cap of USD 50, stopping at USD 40; one paid run. Depends on: SH1a, SH1c, UI1 and SH1e accepted, and the GPU-host smoke re-run passing on the final code.

Part 1, prep (zero spend; may start once SH1a is merged):
- A Bash# runner (tools/cloud/pass1.bsh, glue rule: Bash#; any AWS CLI calls are wrapped there) that:
  - launches ONE g6e.xlarge (NVIDIA L40S 48 GB) in us-west-2 on the vendor's NVIDIA-driver deep-learning base image, with the required management tag, a <=200 GB gp3 volume and the sprint's instance profile;
  - installs bashy, uv and the nanopipe checkout at the frozen commit, plus CUDA torch;
  - serves the teacher on the instance (Qwen3-Coder-30B-A3B-Instruct Q4 GGUF via llama.cpp CUDA, R0-cleared, Apache-2.0);
  - runs the sandbox with rootful podman, no network;
  - runs `nanopipe chain --profile pass1` with per-stage caps and logging (as the GPU-host runner does), checkpoints at least every 30 minutes, syncs artifacts to the sprint's private S3 prefix, and terminates the instance at the end or on any stop condition.
- Stop conditions: projected spend >= USD 40 (instance-hours x on-demand price, checked every 5 minutes); a stage failure; the total wall cap (default 12 h). A budget alarm at USD 40 is set before launch.
- `--dry-run` proves the launch would succeed (DryRunOperation) and prints the plan and the cost projection with no spend.
- profiles/pass1.env: ~150M parameters, ~3B tokens; DATA_CODE_SOURCE as decided (see open item); EVAL_GENERAL on for the before/after benchmark table.

Part 2, the paid run: only after the dependencies above and the conductor's go. Report docs/report-pass1.md: per-stage table (wall time, cost, metrics), the benchmark deltas (CORE, GSM8K, HumanEval, MBPP, domain sets) at the stage boundaries, total spend, and every non-pass classified by cause.

Open item for the owner: The Stack v2 needs a Hugging Face token with the dataset terms accepted (plus the object-store reads, which the AWS credentials cover). Without it, pass 1 takes its code rows from the R0-cleared permissive repositories (smaller and less diverse).

Common rules: commit trailers Sprint: #750, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no account ids, bucket names, host names, addresses, home paths, personal names or credentials (they come from the environment or the vault at run time).

## Owner decision (2026-11-29 ~09:45 PST): code data from the cleared repositories; no Hugging Face token

Pass 1 uses DATA_CODE_SOURCE=cleared-repos: the R0-cleared permissive repositories at their pinned commits, roughly 10-30M code tokens. The Stack v2 path stays in the code for a later run with a token.
Part 1 adds:
- Extend the cleared-repos source from nanochat alone to the R0-cleared code repositories (nanochat, nanoGPT, modded-nanogpt, trl, datatrove, verl, llama.cpp, bashy), each at the commit pinned in THIRD_PARTY.md, with per-file provenance (repository, revision, path, licence).
- Cap code repetition at about 4 passes over the code pool (DATA_CODE_MAX_EPOCHS, default 4); give the rest of the token budget to web and math, never repeat the same files dozens of times.
- The pass-1 report states that code-benchmark results are limited by this choice; they remain valid as before/after deltas inside the pipeline.
