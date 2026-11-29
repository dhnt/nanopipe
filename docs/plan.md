# nanopipe: plan

**Status:** planning (2026-11-28). The sprint and its stories are in `docs/todo/`, managed with `bashy sprint`.

## 1. Goal

Build an LLM training pipeline with the same stages as current frontier models, at nanochat scale, and run it
end to end on one machine with 128 GB of memory and an AMD GPU (Strix Halo class: a Radeon 8060S iGPU, gfx1151,
unified memory). The model should get good at a narrow, checkable domain:
**agentic coding, bash, Bash#, and managing work with `bashy todo` / `bashy sprint`**.

This is not an attempt to match commercial models. A model of 150–300M parameters will not. Success means
every stage is real and inspectable, every stage moves its own metric, and the final model beats its own
SFT checkpoint on the in-domain tasks.

The project is also a real use of bashy's **shapeware** ("software shaping") workflow on a non-trivial app.
The app is implemented first, then lifted into shapeware and shaped stage by stage.

## 2. Decisions

- Base: [nanochat](https://github.com/karpathy/nanochat) `master` at `92d63d4e`, pinned as a dependency.
- Each stage is a Bash# file (`stages/NN-<name>.bsh`). Its Python comes in `~~~py as py` fences, copied from
  nanochat or another permissively licensed project. This is a light rewrite, not a new framework.
- Own BPE tokenizer, 32–64k vocabulary. Consequence: distillation is sequence-level only. Token-level on-policy
  distillation needs the teacher's tokenizer.
- Dense model, no MoE.
- Order of work:
  1. **implement all stages** (phase 1);
  2. **lift into shapeware and shape each stage** as its own surface, in parallel where they do not overlap
     (phase 2).

## 3. The pipeline: what frontier labs do, and the small version

By 2025–26 frontier technical reports have converged on one sequence:
pretrain → mid-train/anneal → long-context → SFT (cold start) → preference / reward → RL (verifiable, then
agentic) → consolidation (distillation or merging) → safety → evaluation, with evals running throughout.
Labs now differ mainly in data filters, RL variants and how they consolidate.

| # | Stage | Frontier practice | nanopipe version |
|---|---|---|---|
| 00 | eval | Low-noise evals that improve steadily, ready before training; private held-out sets | CORE, GSM8K, HumanEval/MBPP + held-out bash, Bash# (`bashy --bashsharp --check` and run) and todo/sprint tasks in a throwaway HOME |
| 01 | data | Quality filtering, exact + MinHash (~0.8) dedup, 13–20-gram decontamination, re-mixing; some synthetic rephrasing | Web (FineWeb-Edu class), code, math, plus a domain corpus from public bashy and Bash# docs and examples; MinHash dedup; decontaminated against stage 00 |
| 02 | tokenizer | BPE trained on the final mix | rustbpe, 32–64k, trained on a sample of the stage-01 mix |
| 03 | pretrain | Dense core (RoPE, GQA, QK-norm, gated MLP); MoE and MLA/sparse attention at scale; Muon spreading (GLM-4.5/5, DeepSeek-V4, Kimi's MuonClip); heavy over-training | ~150M (pass 1) to ~300M params, Muon + AdamW, warmup-stable-decay (WSD) schedule, 2k context |
| 04 | mid-train | Anneal on up-weighted math/code/STEM during the decay phase; decides whether the base model is "RL-ready" | The WSD decay phase (~10–15% of tokens): code, bash, Bash#, chat template, tool-call tokens |
| 05 | long context | Stepwise curriculum (Qwen3 4k→32k; SmolLM3 to 128k), RoPE base change + YaRN, intra-document masking | 2k → 8k → 16k, RoPE base change, document masking, ~3% of tokens |
| 06 | SFT | A small, high-quality cold start: long reasoning traces and tool-use trajectories | Instruction mix + bash/Bash#/todo trajectories from a local open-weight teacher, run and checked in the sandbox |
| 07 | reward model | Bradley–Terry reward models from preference rankings; rubric and self-critique rewards; AI feedback (RLAIF, constitution-style) instead of human raters | A reward head on the SFT model, trained on pairs ranked by a local judge (with a short written constitution) and by verifiers (pass beats fail); held-out pairwise accuracy; reward-hacking probes |
| 08 | DPO | DPO, including "delta learning" from strong-vs-weak pairs (OLMo 3) | DPO on teacher-vs-student and reward-model-ranked pairs |
| 09 | RLVR | GRPO family: DAPO (clip-higher, dynamic sampling, token-level loss), GSPO, CISPO; prompts kept at pass rates 0.1–0.8 | nanochat's GRPO with the DAPO fixes; rewards from unit tests, `bashy --bashsharp --check` and GSM8K |
| 10 | agentic RL | Thousands of sandboxed software and terminal environments, multi-turn, test-based rewards, async rollouts | Tens to hundreds of multi-turn tasks in a network-less container sandbox: shell work, Bash# programs, todo/sprint workflows; outcome reward plus the reward model for open-ended tasks; one-step → multi-step curriculum |
| 11 | distill / merge | On-policy distillation from domain specialists into one model | Sequence-level distillation or weight merging of the stage-09 and stage-10 checkpoints |
| 12 | safety + release | Refusal and red-team data; gating | A small refusal set (destructive commands, secrets), dry-run-first behaviour; GGUF export; served locally |

Sources:
- Pipeline surveys: [frontier-lab training survey](https://jxzhangjhu.github.io/blog/2026/how-frontier-labs-train-llms/),
  [frontier training methodologies](https://djdumpling.github.io/2026/01/31/frontier_training.html),
  [open LLM survey](https://github.com/R00Kie-Liu/R00Kie-Liu.github.io/blob/main/_posts/2026-06-13-open-llm-survey.md).
- Lab reports: [GLM-4.5](https://arxiv.org/pdf/2508.06471), [Kimi K2](https://arxiv.org/pdf/2507.20534),
  [DeepSeek-V3.2](https://arxiv.org/html/2512.02556), [GLM-5](https://arxiv.org/pdf/2602.15763),
  [MiMo-V2-Flash](https://arxiv.org/html/2601.02780v1), [OLMo 3](https://arxiv.org/pdf/2512.13961),
  [Step 3.5 Flash](https://arxiv.org/html/2602.10604v1).

## 4. Where the code comes from

Licences as reported by GitHub on 2026-11-28:

| Source | Licence | Used for |
|---|---|---|
| karpathy/nanochat | MIT | all stages (base) |
| KellerJordan/modded-nanogpt | MIT | stage 03 optimizer and architecture tricks |
| karpathy/nanoGPT | MIT | reference |
| pochenai/nano-llm-posttraining | MIT | stages 06, 08, 09 reference (coverage to confirm) |
| huggingface/trl | Apache-2.0 | stage 07 and 08 losses |
| huggingface/datatrove | Apache-2.0 | stage 01 MinHash |
| volcengine/verl | Apache-2.0 | stage 09 DAPO pieces |
| pytorch/torchtitan | BSD-3-Clause | not in the first version (multi-node only) |
| ahxt/speed_llama3 | none | **excluded** |

**Teacher models:** permissively licensed open-weight models only, served locally (a Qwen3-Coder-30B-A3B-class
model or gpt-oss, both Apache-2.0). We do not use outputs from commercial model services whose terms forbid
training other models. Datasets are licence-checked before download.

## 5. Repository shape (phase 1)

```
dag.md                 source target plus one target per stage, chained by Requires:/Generates:
stages/NN-<name>.bsh   one Bash# file per stage, Python in ~~~py fences
nanopipe               small CLI: source | stages | run STAGE | eval CKPT | status | fixture | chat | serve | stop
profiles/              tiny | smoke | pass1 | target (depth, tokens, steps, seed)
NOTICE, THIRD_PARTY.md origins and licences of every fence
shapeware/             added in phase 2
```

## 5a. Interfaces every stage shares (set by S1, frozen before S2–S12 start)

So that stages can be built **in parallel** and tested in isolation, every stage follows one contract. S1
implements it and its test fixture; later stories may extend it only through the conductor.

- **Home:** `NANOPIPE_HOME` (default `./.nanopipe`). Everything a run writes lives under it:
  - `data/<profile>/`: training shards (`shard_*.parquet`, with a `text` column) plus `manifest.json`;
  - `tokenizer/<profile>/`: the nanochat tokenizer files (`tokenizer.pkl`);
  - `runs/<profile>/<NN>-<stage>/`, which holds:
    - `ckpt/`: nanochat `checkpoint_manager` format;
    - `metrics.json`;
    - `log.txt`;
    - `DONE`, written last and only on success.
- **metrics.json** has fixed top-level keys: `stage`, `profile`, `seed`, `input`, `started`, `finished`, `wall_s`,
  `device`, `torch`, `peak_mem_bytes` and `metrics` (an object of stage-specific numbers). The `input` key is the
  run directory or data the stage read.
- **Stage inputs** come from a static table in `stages/stages.yaml`: name, number, input stage, outputs and
  `Requires:`. A checkpoint-consuming stage refuses to run (exit 2, message on stderr) when its input has no `DONE`. Exceptions:
  - `eval` runs on any checkpoint;
  - `data` has no input; `tokenizer` requires a data manifest; `pretrain` requires data and tokenizer files.
- **Profiles:** `profiles/<name>.env` holds `KEY=value` lines: depth, sequence length, tokens or steps per stage,
  batch size, seed and `DEVICE=auto|cpu|cuda`. `cuda` also means ROCm.
  - `tiny`: CPU, depth 2, a few steps, every stage under ~60 s; used by unit tests.
  - `smoke`: the GPU host, the whole pipeline in under 1 hour.
  - `pass1` and `target`.
- **Fixture:** `nanopipe fixture --profile tiny` trains a 512-target-vocabulary rustbpe tokenizer on built-in text, writes tiny parquet shards, and saves a random-init GPT checkpoint for every
  checkpoint-producing stage's input using nanochat's checkpoint manager. Any stage can then be developed and tested without running the earlier stages.
- **Stage files:** `stages/NN-<name>.bsh`, Bash#, with the Python in a `~~~py as py` fence. A sourced shell helper parses
  the profile; shared Python checks inputs and writes artifacts, and the fence invokes it.
  - Python shared by several stages lives in the `nanopipe/` package (models, checkpoint I/O, metrics writer)
    instead of being copied between fences.
  - nanochat is fetched at the pinned commit by `nanopipe source` into ignored `third_party/nanochat` and imported, not copied, unless a stage changes it. Its upstream commit has no build backend, so uv cannot install it as a package.
- **CLI:** `nanopipe source`, `nanopipe stages [--json]`, `run STAGE --profile P [--seed S]`, `eval RUN_DIR [--json]`,
  `status [--profile P] [--json]`, `fixture --profile P`, `chat`, `serve`, `stop`.
  - Errors go to stderr with exit 2.
  - `--json` prints one JSON object.
- **Device rules:** use torch device `cuda` on ROCm; attention via `torch.nn.functional.scaled_dot_product_attention`;
  bf16 only where the device supports it, else fp32; no fp8; single process with the gloo backend.
- **Tests:** `tests/test_<stage>.py`. Each stage has a `tiny`-profile test (on CPU, seconds) that runs against the
  fixture. `pytest -m "not slow"` must stay under ~5 minutes on a laptop CPU. Nothing in the tests downloads large
  data. Downloads are mocked or use a tiny cached sample.

## 6. Phase 2: shaping

When phase 1 runs end to end, the app is **lifted** into shapeware with the runbooks that ship with bashy
(`bashy kb show shapeware-lift-app`, `shapeware-spec-from-app`, `shapeware-source-from-spec`,
`shapeware-operate-from-dag`).

- One surface per stage (`shapeware/<stage>/`) plus one `pipeline` surface.
  `shapeware/index.bsh` lists and checks them.
- Contracts come from real smoke runs and check structure, not model quality. They check exit codes, JSON keys,
  that checkpoint and metrics files are written, and that stages run in order (running a stage before its
  prerequisite is refused). Metric values are open values. Model-quality deltas live in the run report.
- Each surface's `dag.md` lifecycle has source, build, test, install, run (plus serve and stop where needed).
  Every step has `Effects:` and `Band: unmeasured`.
- Gate 1: the owner reviews each spec. Gate 2: the owner consents before anything runs on the GPU host.
- Each surface is certified with `bashy conform cert` (3 runs) and `bashy conform mutate` (every mutant killed).
- Then the shaping rounds: one isolated work copy per stage surface, in parallel where surfaces do not share
  files. Each candidate is graded and kept or dropped by the owner.

## 7. Hardware, safety and budget

- **Venue:** a Strix Halo class machine. Native Windows PyTorch-ROCm (gfx1151) is the first lane, with about
  107 GB of GPU-visible memory measured. Notes:
  - A WSL lane exists but is memory-capped by default.
  - Known ROCm constraints: attention via PyTorch SDPA (no FlashAttention), no fp8, `torch.compile` optional,
    single process with gloo (no NCCL on an APU).
- **Safety:** a long GPU job on this class of machine has previously hung the iGPU (Windows TDR) and rebooted
  the host. Before any training run:
  - a bounded safety spike;
  - an owner-approved TDR setting;
  - a consent record.
  - Never retry a GPU job after a TDR.
- **Throughput:** about 3,500 tokens/s has been reported for nanochat's default model on Strix Halo
  (≈12 TFLOPS effective), so nanochat's full speedrun size is out of reach. The budget is set by compute (C ≈ 6·N·D):

| Profile | Model | Pretraining tokens | Rough time |
|---|---|---|---|
| smoke | ~10M | 20M | under 1 hour, all 13 stages |
| pass1 | ~150M | 3B | ~2.5 days pretraining + ~2 days post-training |
| target | ~300M | 6B | ~2 weeks (not in the first version) |

- **Cloud fallback:** a single NVIDIA cloud GPU under a small, fixed budget, only with the owner's approval.

Strix Halo / ROCm notes:
[nanochat discussion #363](https://github.com/karpathy/nanochat/discussions/363),
[nanochat-strix-halo](https://github.com/Jovanseetk/nanochat-strix-halo),
[ROCm on Strix Halo](https://www.soothill.io/blog/2026/08/03/rocm-on-strix-halo-without-folklore/),
[Unsloth on Strix Halo](https://sleepingrobots.com/dreams/unsloth-studio-strix-halo/),
[verl on ROCm](https://rocm.blogs.amd.com/software-tools-optimization/verl/README.html).

## 8. Not in the first version

MoE, MLA or sparse attention, fp8, context beyond 16k, human preference data, token-level on-policy
distillation, multi-node training, a release, the ~300M target run.

## 9. Risks

- A GPU hang on the host (mitigation: §7 safety rules).
- ROCm wheel churn (mitigation: pin versions per run and record them).
- Slow RL rollouts on an iGPU (mitigation: small groups, short generations).
- A small model may be too weak for multi-turn agent tasks (mitigation: a one-step → multi-step curriculum,
  judged on deltas).
- Shapeware is not yet proven on a long-running, nondeterministic app. Issues found in bashy's shapeware are
  reported upstream. A blocking issue, or a missing feature that would clearly speed up the work, pauses the
  story until the owner decides.

## 10. Stories

Sprint stories live in `docs/todo/`; see `bashy sprint show` on the managing host.

| Phase | Stories |
|---|---|
| 0 | R0 licence inventory · H1 GPU-host safety spike + consent · H2 cloud fallback cost probe |
| 1 | S1 skeleton · S2 evals · S3 data + tokenizer · S4 pretrain · S5 mid-train + long context · S6 teacher + trajectories · S7 SFT · S8 reward model · S9 DPO · S10 RLVR · S11 agentic RL · S12 distill + safety + release · S13 smoke end to end |
| 2 | L1 lift into shapeware · SH1 shaping round 1 + pass-1 run and report |
