---
id: 3d5dac02eb8a
kind: bug
title: 'PT1: Pretrain streams all shards (no 8-batch loop) + resumable mid-stage checkpoints'
seq: 31
status: done
priority: p1
labels:
    - nanopipe
created: 2026-11-29T18:46:03.495722Z
assignee: codex-gpt6-astra
sprint: 750
sprint_id: f4ffc26c-98a7-5e48-b7dc-5f8e06198782
sprint_title: 'nanopipe: small frontier-shaped LLM pipeline in Bash#'
closed: 2026-11-29T19:48:20.285282Z
closed_by: claude-opus5.5
---

Pass-1 blocker found during P1 prep, root cause confirmed by the conductor (2026-11-29 ~10:50 PST): src/nanopipe/stages/pretrain.py `_tokens()` stops reading data once it holds `seq_len * batch_size * 8 + 1` tokens (about 8 batches), and `_batch()` cycles over that window by step modulo. Introduced in S4 (12b6345). At pass-1 scale (3B tokens) training would loop over ~0.26M tokens. PRODUCT DEFECT.
Fix:
- Stream the training tokens across ALL shards in the manifest in order (a bounded buffer, not the whole corpus in memory), so that every step reads new tokens until the shards are exhausted; then start a new epoch and record `epochs` in metrics.json.
- Check the same pattern in midtrain and longctx; fix it there if present.
- Mid-stage checkpoints: write a resumable checkpoint (model, optimizer, step, data position) every PRETRAIN_CKPT_EVERY steps (pass1 profile: about every 30 minutes of training), and resume from it when the stage is re-run with the same inputs. The tiny profile's behaviour and metric keys stay as certified.
- Tests: a test that the steps of a run touch tokens from every shard (no cycling within the first epoch); a resume test.
Acceptance: shapeware/pretrain (and midtrain/longctx if touched) pass cert 3 runs and mutate all killed with BASHY_HINTS=off; tests pass. Do not edit existing assertions; report needed changes instead.
Common rules: start from origin/main; commit trailers Sprint: #750, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials. Finish within 40 minutes of runtime; the owner's pause starts at 1:00 PM PST.
