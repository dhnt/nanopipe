# Cloud validation report (Sprint 750, P1)

Date: 2026-11-29 (PST). Owner decision the same evening: this sprint validates the pipeline. The full pass-1
run (about 15-17 h) is deferred, to be started later, fixing issues as they come up.

## Result

**Every stage works on the GPU.** One g6e.xlarge (NVIDIA L40S, 44.4 GiB usable) in us-west-2 ran the full
chain at smoke size through `tools/cloud/pass1.bsh`:

- all 13 stages exited 0, each with DONE and metrics.json;
- all 9 boundary evaluations exited 0;
- every training stage ran on CUDA (trajectories is data generation, so it runs on the CPU).

Run: `pass1-20261130T020540Z-c548acc`, 1 h 42 min including setup, USD 3.36.

| Stage | Wall (s) | Peak GPU memory |
|---|---|---|
| data | 48 | - |
| tokenizer | 4 | - |
| pretrain | 37 | 1.6 GiB |
| midtrain | 12 | 5.1 GiB |
| longctx | 21 | 10.6 GiB |
| trajectories | 141 | - (teacher on llama.cpp) |
| sft | 5 | 5.1 GiB |
| rm | 20 | 0.6 GiB |
| dpo | 7 | 0.5 GiB |
| rlvr | 456 | 1.2 GiB |
| agent-rl | 125 | 0.5 GiB |
| distill | 7 | 1.2 GiB |
| release | 9 | 0.6 GiB |

Each boundary evaluation took about 195 s (CORE, GSM8K and the domain sets at the smoke limit).

**What the run proved, beyond exit codes**
- **The teacher is real.** It ran the cleared Qwen3-Coder-30B-A3B as a Q4 GGUF on llama.cpp CUDA
  (teacher_fake 0), and 73% of its sandbox trajectories passed their verifier.
- **The reward model's judge is the local teacher.** RM held-out pairwise accuracy is 0.80.
- **The sandbox has no network.** Rootful podman with `--network none` was verified at setup, and the
  trajectories and agent-RL stages ran in it.
- **Pass-1 size pretraining fits and trains.** In a later attempt at the pass-1 profile (about 150M
  parameters, 3B tokens), pretraining ran 55 min without running out of memory. It reached step 7,000 of
  91,553 at about 2.9 steps/s, and the loss fell from 10.40 to 2.39.

## Issues found and fixed

Each commit records its root cause.

| Commit | Symptom | Root cause | Class |
|---|---|---|---|
| 9192d34 | teacher setup: `unknown flag: --depth` | bashy's built-in git has no shallow fetch; the runner now uses the system git | tool gap (filed for bashy) |
| c548acc | `CMAKE_CUDA_COMPILER-NOTFOUND` | the image's CUDA toolkit is not on the boot script's PATH | venue |
| 34dad92 | pass-1 pretrain: CUDA out of memory | the teacher (18.4 GiB) stayed on the GPU for the whole run; it is now served only around trajectories and rm | venue resource plan |
| 6ab94a6, edb26e9 | setup took about 45 min | the teacher GGUF (17.3 GiB) and the llama.cpp CUDA build are now kept in the private prefix and reused; setup is about 10 min | improvement |

## Open for the full pass-1 run (deferred)

- **Time caps.** Pretrain needs about 8.8 h at 2.9 steps/s, above the default 8 h stage cap. The later stages
  have not been timed at pass-1 size. Start with `PASS1_CAP_PRETRAIN_S=34200`, about 2x caps on the later
  stages and `PASS1_WALL_CAP_S=61200` (projected at most USD 32.5).
- **Benchmarks.** HumanEval and MBPP were skipped at smoke size, because `profiles/smoke.env` has no
  `EVAL_OCI_IMAGE`. `profiles/pass1.env` sets it.
- **Capacity.** g6e.xlarge capacity in us-west-2 was short for 30-60 min at a time. The launcher retried
  every 5 min across all zones.

## Spend

USD 9.19 in total:

| Run | Cost (USD) |
|---|---|
| Two setup failures | 0.69 |
| The validation run | 3.36 |
| Pass-1 attempt 1 (out of memory) | 1.26 |
| Pass-1 attempt 2 (stopped for the time cap) | 2.13 |
| Pass-1 attempt 3 (stopped by the owner's rescope) | 1.75 |

Every instance is confirmed terminated. The budget alarm is set on an EC2 and S3 only budget.

## Addendum: the full pass-1 run (Sprint 758, P1)

Date: 2026-11-30 to 12-01 (PST). The full pass-1 profile ran end to end on one g6e.xlarge in three sessions; each
later session restored the home of the one before it and skipped the stages already done there.

| Session | Run | Commit | Result | Cost (USD) |
|---|---|---|---|---|
| 1 | `pass1-20261130T105030Z-aa97958` | aa97958 | data to midtrain done; longctx failed (exit 2) | 18.73 |
| 2 | `pass1-20261130T223617Z-05237a3` | 05237a3 | restored 1; longctx failed again (exit 2, CUDA out of memory) | 0.82 |
| 3 | `pass1-20261130T231635Z-9938c58` | 9938c58 | restored 1; longctx to release all done, with every boundary evaluation | 7.82 |

Total USD 27.37, within the USD 33 approval. Every instance is confirmed terminated.

**Time per stage at pass-1 size** (seconds; boundary evaluations in the last column).

| Stage | Wall | Evaluation after it |
|---|---|---|
| data | 238 | - |
| tokenizer | 20 | - |
| pretrain | 31,757 (8.8 h) | 1,501 |
| midtrain | 328 | 971 |
| longctx | 822 | 1,543 |
| trajectories | 477 | - |
| sft | 14 | 863 |
| rm | 99 | - |
| dpo | 52 | 1,569 |
| rlvr | 163 | 1,546 |
| agent-rl | 1,975 | 1,552 |
| distill | 88 | 1,534 |
| release | 161 | 1,545 |

Outside pretraining, the boundary evaluations take most of the time (about 26 min each). A follow-up session
that trains one SFT arm and evaluates it therefore costs about 30 min per arm.

**Scores** (CORE on 200 examples; GSM8K). After pretraining: 0.280, 0.010. After midtraining: 0.275, 0.010. After
longctx: 0.270, 0.015. After SFT: 0.275, 0.005. After DPO and every stage up to distill: 0.235, 0.005. Release:
0.210, 0.000. HumanEval, MBPP, bash and Bash# are 0 at this size. A model of about 150M parameters on 3B tokens is
expected to be near the floor on these. The run proves the chain works and sizes it; it does not measure quality.
Agent RL ran its 16 steps with reward 0 and loss 0 throughout: the model solves none of the sandbox tasks, so every
advantage is zero. That is expected at this size, not a defect.

**Issues found and fixed during the run.** Each commit records its root cause.

| Commit | Symptom | Root cause | Class |
|---|---|---|---|
| d2970a4 | session 1, longctx: nanochat `assert T > 1` (exit 2) | the document windowing could leave a 2-token window, which gives a 1-token input; windows under 3 tokens are no longer made | product defect |
| 9b86e76 | a restored session would rerun every stage | the restored home was not consulted; a stage already DONE with metrics there is now skipped and recorded as "done in RUN" | product gap |
| 9938c58 | session 2, longctx: CUDA out of memory at seq_len 8192 | the per-document path took `2 x batch_size` windows of up to seq_len + 1 tokens each, past the single-document budget; it now stops at `batch_size x (seq_len + 1)` tokens | product defect |

The empty stage logs of session 1 were fixed in the same sprint (P2: trace, progress and ETA per stage). Session 3's
logs, trace and progress files are all populated, and its ETA was served while it ran.

**Outputs kept.** In the private prefix under `runs/pass1-20261130T231635Z-9938c58/home`: every stage directory from
pretrain to release, with checkpoints, trajectories, metrics and evaluation JSON. The J3 and D3 follow-up restores this home.
