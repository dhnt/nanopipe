# Phase 1 report: every stage implemented, smoke run end to end on the GPU host

**Date:** 2026-11-29. **Sprint:** 750, Phase 1 (stories R0, H1, H2, S1–S13).
**Result:** all 13 stages and the trajectories side stage ran in one clean, uninterrupted run on the GPU host, from
an empty home, in **14.5 minutes**. Every stage exited 0, and the GPU health check stayed clean before the run and
after every stage. The same chain also runs on CPU with the tiny profile in about 25 s (`tests/test_chain.py`).

## Venue

| | |
|---|---|
| Machine | Strix Halo class, Radeon 8060S iGPU (gfx1151), unified memory, native Windows |
| PyTorch | 2.9.1+rocmsdk20260116 (AMD Windows ROCm 7.2 wheels), bf16, SDPA attention, single process |
| Teacher | Qwen2.5-Coder-1.5B-Instruct (Apache-2.0), Q4_K_M GGUF, llama.cpp CPU build, on the host CPU |
| Sandbox | network-less containers on a separate podman machine (rootful connection), proved not to be the default machine |
| Profile | `smoke` (8-layer, 256-wide model; 2k → 8k context; budgets bounded per stage) |
| Safety | Windows TDR delay left at 2 s; per-stage 15-minute cap; 60-minute total; GPU event log and watchdog dumps checked after every stage: 0 events, no new dumps |

## The clean run

| Stage | Wall s | Device | Key metrics (smoke scale) |
|---|---|---|---|
| 01 data | 14.6 | cpu | 5,157 rows after MinHash dedup and 13-gram decontamination |
| 02 tokenizer | 0.8 | cpu | own BPE, 32,768 vocabulary, 4.53 bytes/token on held-out text |
| 03 pretrain | 26.9 | gpu | 100 steps, loss 10.40 → 5.98, 7.6k tokens/s, peak 2.15 GB |
| 04 midtrain | 62.6 | gpu | WSD decay on the up-weighted mix, train loss 7.84 → 4.83, 0.82M tokens |
| 05 longctx | 202.3 | gpu | 2,048 → 8,192 context, 1.22M tokens, document masking |
| 05a trajectories | 68.2 | cpu + sandbox | 22 teacher episodes in the sandbox, 9 passed (41%), 3 verifier-ranked pairs |
| 06 sft | 8.2 | gpu | train loss 8.96 → 8.04 on 3 general + 9 trajectory examples; domain pass rate 0.0 → 0.0 |
| 07 rm | 19.2 | gpu | Bradley–Terry, 5 pairs (3 verifier, 2 judged by the local teacher); loss 0.98 → 0.35; held-out 1/1 |
| 08 dpo | 0.1 | gpu | 2 training pairs; loss 0.69 → ~0; reward-model win rate vs SFT 0.75 |
| 09 rlvr | 184.6 | gpu + sandbox | GRPO/DAPO; 1 update, then dynamic sampling found no prompt with a learning signal (recorded) |
| 10 agent-rl | 162.3 | gpu + sandbox | 16 tasks, 24 eval episodes; pass rate 0.0 → 0.0 |
| 11 distill | 6.4 | gpu | merge beat sequence distillation on held-out loss (7.13 vs 8.32) |
| 12 release | 8.6 | gpu | refusal set 18/18; safetensors export (63 tensors); GGUF is a known gap |
| **total** | **~870 s** | | **one run, 14.5 min wall including the sandbox and teacher setup** |

**What these numbers mean.** The smoke profile proves that the pipeline runs end to end on the real venue, with
real data, a real teacher, a real sandbox and real training. It is not a model-quality result. The model sees about
3M tokens in total, and each post-training stage uses a handful of examples. So the domain pass rates stay at 0, and
the RM/DPO accuracies are measured on one to four items. The pass-1 run (~150M parameters, ~3B tokens) is where
quality deltas are expected.

## What it took: the Windows GPU host found 20 real defects

Each one was diagnosed to its root cause before it was fixed, and each fix is its own commit with the cause in the
message.

- **In nanopipe** (fixed here):
  - stage entry went through two different paths, so four stages ran as stubs in the chain;
  - inputs between stages were not wired outside the tiny profile (SFT, DPO, RLVR inputs);
  - the eval judge leaked 650–800 MB temp homes;
  - text I/O and subprocess pipes used the Windows code page;
  - tensors were created on the CPU while the model was on the GPU;
  - RLVR cast the model to fp32 and broke nanochat's bf16 rotary buffers;
  - the RLVR container command and the stage-10 sandbox client environment did not work on Windows;
  - bind-mounted episode folders refused `chmod`; named volumes are used instead;
  - the reward-model split could leave one side empty;
  - the stage-10 smoke budget was sized for minutes, not seconds, per container.
- **In bashy** (reported upstream, worked around here with a recorded owner decision where they blocked):
  - Bash# Python fences start with an almost empty environment;
  - Windows exports `/c/...` paths, which crashed the ROCm runtime;
  - `env` lists unexported variables;
  - `dirname` does not handle backslash paths;
  - `mktemp` returns msys paths;
  - `bashy` is missing from its own login PATH over ssh;
  - a panic when a child process exits non-zero;
  - agent hints on stderr make contract checks flaky;
  - `todo`/`sprint` in a fresh HOME self-clone and download Go.

## Gaps carried to pass 1

- **General SFT mix:** the smoke run uses the committed seed set; a builder from the R0-cleared sources is needed.
- **RLVR task builder:** the smoke run uses a 5-task authored set; Python-code tasks need a sandbox image with Python.
- **Code data:** the smoke run takes code rows from the pinned nanochat checkout. The Stack v2 needs a Hugging Face
  token and an object-store client.
- **todo/sprint tasks:** off in this run until bashy's fresh-HOME behaviour is fixed.
- **GGUF export:** nanochat's architecture has no faithful llama.cpp mapping; the release serves safetensors through
  nanopipe's own server.
- **Teacher:** the 20–30B cleared teachers replace the 1.5B smoke teacher.

## Reproduce

On the GPU host: `tools/gpu-host/smoke-setup.ps1`, then `tools/gpu-host/smoke-run.ps1`. Setup and safety rules are
in `docs/gpu-host.md`. On any machine, CPU only: `uv run python -m pytest tests/test_chain.py`.
