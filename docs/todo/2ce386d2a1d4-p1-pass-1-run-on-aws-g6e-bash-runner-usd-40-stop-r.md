---
id: 2ce386d2a1d4
kind: task
title: 'P1: Pass-1 run on AWS g6e (Bash# runner, USD 40 stop) + report'
seq: 29
status: done
priority: p1
labels:
    - nanopipe
    - cloud
created: 2026-11-29T17:31:31.865133Z
assignee: claude-opus5.5
sprint: 750
sprint_id: f4ffc26c-98a7-5e48-b7dc-5f8e06198782
sprint_title: 'nanopipe: small frontier-shaped LLM pipeline in Bash#'
closed: 2026-11-30T07:12:23.109459Z
closed_by: claude-opus5.5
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

## Code data for pass 1 (2026-11-29 ~09:55 PST): open item, deferred by the owner

Default, so the prep can proceed: DATA_CODE_SOURCE=cleared-repos. That is the R0-cleared permissive repositories (nanochat, nanoGPT, modded-nanogpt, trl, datatrove, verl, llama.cpp, bashy) at their pinned commits with per-file provenance, and code repetition capped at about 4 passes (DATA_CODE_MAX_EPOCHS, default 4), with the rest of the budget going to web and math.
The owner may still choose The Stack v2 by adding a Hugging Face token before the paid run; the runner then switches DATA_CODE_SOURCE=stack-v2 with no code change. The pass-1 report states which source was used and, for cleared-repos, that the code benchmarks are limited by it.

## Sprint focus (owner, 2026-11-29 ~10:00 PST): get the pipeline up and running

Pass 1 proves the whole pipeline runs end to end at pass-1 scale; benchmark quality is not its goal. So:
- The paid run no longer waits for UI1 and SH1e (console and stage adapters): it depends on SH1a and SH1c accepted plus the GPU-host smoke re-run on that code. UI1 and SH1e continue in parallel; if they land first, they are included.
- Code data stays on the cleared-repos default; the code-benchmark scores are reported but not judged.
- Acceptance for the run: every selected stage of the full rung finishes with DONE and metrics on CUDA, within the USD 40 stop; every non-pass is classified by cause.

## Worker scope for this assignment (2026-11-29 ~10:10 PST): Part 1 only, no AWS calls

Build Part 1 without credentials: tools/cloud/pass1.bsh with --dry-run and the cost projection, profiles/pass1.env, the cleared-repos code source extended to the R0 repositories with DATA_CODE_MAX_EPOCHS, and unit tests that run the runner against a fake `aws` on PATH (launch, poll, stop conditions incl. projected spend >= USD 40, sync, terminate). Do not call AWS or any network service; the conductor runs the real dry run and the paid run. Commit and stop; Part 2 is not yours.
