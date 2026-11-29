# nanopipe

A small LLM training pipeline with the same stages as current frontier models (DeepSeek, Kimi, GLM, Qwen,
OLMo and others), at [nanochat](https://github.com/karpathy/nanochat) scale. It is meant to run end to end on
**one machine with 128 GB of memory and an AMD GPU** (for example a Ryzen AI Max+ 395, Strix Halo).

**Status: planning.** There is no code yet. The plan is in [`docs/plan.md`](docs/plan.md), and the work is tracked
as stories in [`docs/todo/`](docs/todo/).

## The stages

| # | Stage | What it does |
|---|---|---|
| 00 | eval | General benchmarks plus held-out domain tasks (bash, Bash#, todo/sprint workflows) |
| 01 | data | Mix web, code and math data; MinHash dedup; n-gram decontamination |
| 02 | tokenizer | Own BPE tokenizer, 32–64k vocabulary |
| 03 | pretrain | Dense transformer, Muon + AdamW, warmup-stable-decay schedule |
| 04 | mid-train | Annealing on up-weighted code, bash, Bash# and tool-call data |
| 05 | long context | 2k → 8k → 16k curriculum |
| 06 | SFT | Instruction, reasoning and tool-use trajectories from a local open-weight teacher |
| 07 | reward model | Bradley–Terry reward model trained on AI-feedback and verifier-ranked pairs |
| 08 | DPO | Preference tuning on strong-vs-weak pairs |
| 09 | RLVR | GRPO with DAPO-style fixes; rewards from tests and checkers |
| 10 | agentic RL | Multi-turn tasks in a network-less container sandbox |
| 11 | distill / merge | Consolidate the RL checkpoints |
| 12 | safety + release | Refusal data, GGUF export, served locally |

Each stage is a [Bash#](https://github.com/qiangli/bashy) file. The Python inside each one comes, in fenced
blocks, from nanochat and other permissively licensed projects (see [`NOTICE`](NOTICE)). A literate `dag.md`
chains the stages, so `bashy dag --list` shows the whole pipeline and any stage can be re-run.

## Requires

- [bashy](https://github.com/qiangli/bashy) (bash + Bash# + `bashy dag`, `bashy sprint`, `bashy conform`)
- [uv](https://github.com/astral-sh/uv)
- PyTorch built for ROCm for your GPU

## Licence

MIT. Third-party code and data are listed in [`NOTICE`](NOTICE).
