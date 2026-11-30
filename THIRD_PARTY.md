# Third-party sources — licence and source inventory

Completed 2026-11-29 for story `2c7ec12b26ef` (R0). Seed: `NOTICE` and
`docs/plan.md` §4. Method: GitHub REST API (licence + default-branch HEAD)
and Hugging Face Hub API (licence tags + revision) checked 2026-11-29.
Nothing was downloaded, cloned or vendored for this inventory.

Rule for fenced code (from the story): fenced third-party code keeps an
origin header naming repository, commit and licence, and `NOTICE` /
this file are updated in the same commit. Permissive licences only
(MIT, BSD, Apache-2.0). Template header:

```
# Origin: <repository URL> @ <full commit sha> (<licence SPDX>)
# Fenced into stages/<NN>-<name>.bsh; see NOTICE and THIRD_PARTY.md.
```

## 1. Code fenced into stages (all permissive, all cleared)

| Source | URL | Pinned commit (branch date) | Licence | Used for | Attribution |
|---|---|---|---|---|---|
| karpathy/nanochat | https://github.com/karpathy/nanochat | `92d63d4e8bb4df75c3b71618f31ddde2378b2bcd` (master, 2026-07-03; matches the plan pin) | MIT | base for all stages | MIT notice in fence header |
| karpathy/rustbpe | https://github.com/karpathy/rustbpe | `ddf848f6961a0655dc8693742fc338e5682c0d3b` (master, 2026-01-03) | MIT | stage 02 tokenizer training | MIT notice in fence header |
| KellerJordan/modded-nanogpt | https://github.com/KellerJordan/modded-nanogpt | `4ea6b937337a4889b8cfe3f38a93d120048d8f71` (master, 2026-09-28) | MIT | stage 03 optimizer and architecture tricks | MIT notice in fence header |
| karpathy/nanoGPT | https://github.com/karpathy/nanoGPT | `3adf61e154c3fe3fca428ad6bc3818b27a3b8291` (master, 2025-11-12) | MIT | minimal reference | MIT notice in fence header |
| pochenai/nano-llm-posttraining | https://github.com/pochenai/nano-llm-posttraining | `e131afac4ab133eb89cf46964edde127b8c36a11` (main, 2026-08-04) | MIT | stages 06, 08, 09 reference (see coverage note) | MIT notice in fence header |
| huggingface/trl | https://github.com/huggingface/trl | `7d3c60afefbf3f4599e96031ccdf6888457bf1f2` (main, 2026-11-27) | Apache-2.0 | stages 07 and 08 losses; the stage-07 reward-model trainer. Stage 07 fences `RewardTrainer.compute_loss` (Bradley-Terry NLL + `center_rewards_coefficient`) into `src/nanopipe/rm/bradley_terry.py` | Apache-2.0 notice in that file's origin header |
| huggingface/datatrove | https://github.com/huggingface/datatrove | `13700b8a016cc8b03b2f8326c8409b435660c2a8` (main, 2026-11-23) | Apache-2.0 | stage 01 MinHash dedup | Apache-2.0 notice in fence header |
| volcengine/verl | https://github.com/volcengine/verl | `22a8903ae6e661adc19ea9f8af2b9397eb5773c9` (main, 2026-11-28) | Apache-2.0 | stage 09 DAPO pieces | Apache-2.0 notice in fence header |
| ggml-org/llama.cpp | https://github.com/ggml-org/llama.cpp | `918fe468dbaae80bcdaf975c1b368023f2578ead` (master, 2026-11-28) | MIT | stage 12 GGUF export | MIT notice in fence header |
| pytorch/torchtitan | https://github.com/pytorch/torchtitan | `b3e6a66dd65e513916212e5cba5b038619da5b30` (main, 2026-11-28) | BSD-3-Clause | cleared but NOT in the first version (multi-node only) | n/a until used |
| qiangli/bashy | https://github.com/qiangli/bashy | `5715541607b6cbed79375451c761097dabbdd926` (main, 2026-11-29) | BSD-3-Clause | domain corpus (public docs/examples) and Bash# reference | BSD notice in fence header |

Stage 06 uses the nanochat row above specifically from `scripts/chat_sft.py`:
the chat/tool template, BOS-aligned rendering, and assistant-only loss mask are
fenced in `stages/06-sft.bsh` and adapted in `src/nanopipe/stages/sft.py`.

### pochenai/nano-llm-posttraining coverage (confirmed 2026-11-29)

The repo (`src/`) covers **SFT** (`sft.py`, `identity_sft.py`),
**DPO** (`dpo.py`), **GRPO** (`grpo.py`, `grpo_cot*.py`,
`grpo_countdown*.py`) and rejection-sampling fine-tuning (`rft.py`).
It covers **no reward model**: there is no Bradley–Terry trainer —
code search for `RewardTrainer` returns 0 hits, and reward signals are
rule-based verifiers (`gsm8k_rewards.py`, `countdown_rewards.py`,
`ifeval_rewards.py`). Stage 07 therefore takes its trainer from
`huggingface/trl`, not from this repo. Note: the repo ships
`src/ifeval_claude_answers.json` (Claude-generated); that data file is
never fenced or used here (see §4).

### Derived files in `src/nanopipe/` (same rule as fences)

| File | Origin | Licence | What was taken |
|---|---|---|---|
| `src/nanopipe/agent_rl/train.py` | karpathy/nanochat `scripts/chat_rl.py` @ `92d63d4e8bb4df75c3b71618f31ddde2378b2bcd` | MIT | mean-baseline advantages, token-level policy-gradient loss, rollout padding, linear LR ramp-down; extended with multi-turn episodes, dynamic sampling and reward-model shaping |

## 2. Datasets (all cleared or replaced)

Licence tags and revisions below are what the Hub API reported on
2026-11-29 (`sha` = dataset-repo HEAD then; re-pin at download time in
S3/S2 and record the digest in the manifest).

| Dataset | URL | Revision | Licence | Allowed use | Attribution needed |
|---|---|---|---|---|---|
| FineWeb-Edu (web) | https://huggingface.co/datasets/HuggingFaceFW/fineweb-edu | `87f09149ef47` | ODC-By-1.0 | training yes; redistribution of derived shards yes, with attribution | yes (credit + link) |
| smollm-corpus (web + educational code supplement) | https://huggingface.co/datasets/HuggingFaceTB/smollm-corpus | `3ba9d6057741` | ODC-By-1.0 | same as above | yes |
| The Stack v2, permissive-licence slice only (code) | https://huggingface.co/datasets/bigcode/the-stack-v2 | `e565caa3a78c` (gated: auto-approved) | mixed per file (Hub tag `other`); S3 filters to MIT/BSD/Apache-2.0 files using the dataset's per-file licence metadata | training on the slice yes; redistribution of derived shards of the slice yes, keeping per-file provenance | yes |
| GSM8K (math train + eval) | https://huggingface.co/datasets/openai/gsm8k | `740312add88f` | MIT | training yes; redistribution yes | yes (MIT notice) |
| MATH (math train) | https://huggingface.co/datasets/EleutherAI/hendrycks_math | `21a5633873b6` | MIT | training yes; redistribution yes | yes (MIT notice) |
| OpenAssistant oasst1 (SFT seed) | https://huggingface.co/datasets/OpenAssistant/oasst1 | `fdf72ae0827c` | Apache-2.0 | training yes; redistribution yes | yes (Apache notice) |
| Local teacher trajectories (SFT/RM/DPO/RL inputs, made in S6) | n/a (generated, run and checked in the sandbox) | n/a | no third-party licence: outputs of the cleared teachers below | unrestricted | n/a |
| Refusal set, stage 12 (destructive commands, secrets) | authored in-repo | n/a | none | unrestricted | n/a |
| Held-out bash / Bash# / todo-sprint suites, stage 00 | authored in-repo | n/a | none | unrestricted | n/a |

### Eval-only datasets (never trained on, never redistributed)

| Dataset | URL | Revision | Licence | Note |
|---|---|---|---|---|
| MMLU (CORE constituent) | https://huggingface.co/datasets/cais/mmlu | `c30699e8356d` | MIT | eval + decontamination reference |
| ARC (CORE constituent) | https://huggingface.co/datasets/allenai/ai2_arc | `210d026faf99` | CC-BY-SA-4.0 | eval + n-gram decontamination reference only; sharealike data is not trained on or redistributed |
| HumanEval | https://huggingface.co/datasets/openai/openai_humaneval | `7dce6050a7d6` | MIT | eval only (keeps the benchmark uncontaminated) |
| MBPP | https://huggingface.co/datasets/google-research-datasets/mbpp | `4bb6404fdc6c` | CC-BY-4.0 | eval only, with attribution |

`CORE` in the plan is the DCLM CORE metric (arXiv 2406.11794) as
implemented by nanochat's `core_eval.py`; its constituents are
individually listed above. HellaSwag is excluded from our CORE subset
(see §4); the S2 story records the exact task list.

## 3. Teacher models (both cleared, Apache-2.0, served locally)

| Model | URL | Revision | Licence | Allowed use | Attribution needed |
|---|---|---|---|---|---|
| Qwen3-Coder-30B-A3B-Instruct | https://huggingface.co/Qwen/Qwen3-Coder-30B-A3B-Instruct | `b2cff646eb4bb1d68355c01b18ae02e7cf42d120` (ungated) | Apache-2.0 | local serving; outputs may train our models (no output-use restriction in the licence) | model-card credit |
| gpt-oss-20b | https://huggingface.co/openai/gpt-oss-20b | `6cee5e81ee83` (ungated) | Apache-2.0 | same as above | model-card credit |
| Qwen2.5-Coder-1.5B-Instruct (smoke profile only, Q4 GGUF) | https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct (GGUF: Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF) | `2e1fd397ee46` (GGUF `f86cb2c1fa58`, ungated, checked 2026-11-29) | Apache-2.0 | local serving via llama.cpp's CPU build for the smoke run; outputs may train our models | model-card credit |

Note: the base `Qwen/Qwen3-Coder-30B-A3B` repo required auth over
anonymous Hub API on 2026-11-29; the `-Instruct` variant (what S6
needs for trajectories) is ungated and is the pinned teacher.

## 4. Excluded list (with reasons)

| Source | Reason |
|---|---|
| ahxt/speed_llama3 | No licence (GitHub API reports `licence: null`): all rights reserved. Excluded. |
| Outputs of commercial model services (e.g. ChatGPT/GPT-4/Claude-generated sets such as Alpaca, WizardLM, MetaMathQA, Orca; and `src/ifeval_claude_answers.json` inside the pinned nano-llm-posttraining checkout, verified present) | Provider terms forbid training other models. Excluded as a class: any SFT/preference set whose card or generator terms restrict training use is rejected at selection time (S3/S7). |
| HuggingFaceTB/smoltalk | No licence declared on the Hub (API `licence: null`, 2026-11-29). Not cleared; SFT uses oasst1 + GSM8K/MATH + local trajectories instead. (Nanochat's `tasks/smoltalk.py` references it; we do not follow.) |
| HellaSwag (`Rowan/hellaswag`) | No licence tag on the Hub mirror, and the upstream `rowanz/hellaswag` repo is DMCA-blocked on GitHub (HTTP 451, takedown notice dated 2026-09-14). Excluded from the CORE subset. |
| Human preference datasets | Not used in the first version (plan §8); stage-07 pairs are ranked locally by verifier + local judge. |
| pytorch/torchtitan | Cleared (BSD-3-Clause) but out of scope for v1; listed in §1 for the record. |

## 5. Per-story clearance

- S2 evals: MMLU, ARC (eval-only), GSM8K, HumanEval, MBPP (eval-only), held-out suites (own) — cleared.
- S3 data/tokenizer: FineWeb-Edu, smollm-corpus, Stack-v2 permissive slice (licence filter is S3 work), GSM8K/MATH, rustbpe, datatrove — cleared.
- S4/S5 pretrain/anneal: no new sources (stage-01 mix + modded-nanogpt) — cleared.
- Stage 03 implementation: `src/nanopipe/stages/pretrain.py` adapts the
  Newton-Schulz Muon update from pinned nanochat MIT code, which credits
  modded-nanogpt MIT. `stages/03-pretrain.bsh` imports the pinned nanochat
  model and checkpoint manager. No modded-nanogpt optional tricks are enabled
  in the small-scale baseline (`modded_nanogpt_tricks=0` in metrics).
- S6 teacher/trajectories: both teachers Apache-2.0, local serving — cleared.
- S7 SFT: oasst1, GSM8K/MATH reformatted, local trajectories — cleared.
- S8/S9/S10/S11 RM/DPO/RLVR/agentic: locally generated pairs + trl/verl/posttraining code — cleared.
- S12 distill/safety/release: own refusal set, llama.cpp for GGUF — cleared.

No dataset or teacher the later stories need is left uncleared; every
replacement above is final for v1. Licence re-checks happen at download
time in S2/S3 (record the digest in the data manifest); any licence
change there re-opens that row before use.

## 6. Follow-up sprints 758 (LLM-JEPA) and 759 (typed decisions)

Checked 2026-11-30 (stories J0 `ad6fb34c1017` and D0 `e8f5e3336fd9`) with the GitHub REST API (licence and
default-branch HEAD) and the Hugging Face Hub API (licence tag and revision). Nothing was downloaded, cloned or
vendored for this record.

### Code and papers

| Source | URL | Pinned commit / revision | Licence | Used for | Attribution |
|---|---|---|---|---|---|
| galilai-group/llm-jepa | https://github.com/galilai-group/llm-jepa | `ea0017c654ad917066ff32afc88276bea8ca5f7e` (main, 2026-04-15) | Apache-2.0 | reference for the stage-06 `jepa` implementation (cosine embedding term over paired views) | Apache-2.0 notice in an origin header if any code is adapted |
| NandhaKishorM/laya | https://github.com/NandhaKishorM/laya | `3ae0152e3646563e2002839979bc4f739fc1e607` (main, 2026-11-30) | Apache-2.0 | reference for per-(type, option count) temperature calibration in stage 06b | Apache-2.0 notice in an origin header if any code is adapted |
| mpuig/system-one | https://github.com/mpuig/system-one | `ed076ed47d5e09187b66697982f6aa65263387dc` (main, 2026-09-23) | MIT (code; its released weights keep their base model's licence and are not used) | reference for the decoder decision head and ECE reporting | MIT notice in an origin header if any code is adapted |
| LLM-JEPA paper (Huang, LeCun, Balestriero), arXiv 2509.14252 | https://arxiv.org/abs/2509.14252 | v-latest, read 2026-11-29 | CC BY-NC-SA 4.0 (text) | cited only; no text is copied (non-commercial share-alike) | citation |
| "Small Heads, Strong Decisions" (Rastogi), arXiv 2611.15592 | https://arxiv.org/abs/2611.15592 | read 2026-11-29 | CC BY 4.0 | cited; design of the cosine head | citation |
| "Jeva: System One Models from First Principles" (Li & Wang), arXiv 2610.18773 | https://arxiv.org/abs/2610.18773 | read 2026-11-29 | CC BY 4.0 | cited; two-order agreement filter for teacher labels | citation |

### Models

| Model | URL | Revision | Licence | Used for |
|---|---|---|---|---|
| Qwen/Qwen3-0.6B | https://huggingface.co/Qwen/Qwen3-0.6B | `c1899de289a04d12100db370d81485cdf75e47ca` | Apache-2.0 | Sprint 759 control backbone (`DECIDE_BACKBONE=hf:Qwen/Qwen3-0.6B@c1899de...`); loaded through `INIT_FROM=hf:` (K4); not redistributed |

### Libraries

| Library | URL | Version | Licence | Used for |
|---|---|---|---|---|
| transformers | https://github.com/huggingface/transformers | `>=5.0.0` (locked 5.24.1 in `uv.lock`) | Apache-2.0 | optional extra `hf` only: loads an `INIT_FROM=hf:` base model in `src/nanopipe/hf.py` (K4); imported lazily, not needed by the default install; no code copied |

### Training data for 758 / 759

| Source | Status | Use |
|---|---|---|
| Local teacher trajectories (section 2) | cleared (ours) | J1 pairs (task description, verified command or Bash#); D1 sandbox-verified yes/no decisions |
| GSM8K train (section 2, MIT) | cleared | J1 pairs (question, worked answer); D1 yes/no "is this final answer correct" built from gold answers |
| Local teacher labels (section 3 teachers, Apache-2.0) | cleared | D1 questions with no gold answer, kept only when the teacher answers the same under two option orders |
| NL-RX (regex pairs), https://github.com/nicholaslocascio/deep-regex | cleared (MIT, GitHub API 2026-11-30); **not used in MVP** | outside the nanopipe domain (bash, Bash#, todo); a later grid may add it |
| Spider (text-to-SQL), https://huggingface.co/datasets/xlangai/spider | **excluded** | the data is CC BY-SA 4.0 (Hub tag; the code repo is Apache-2.0): share-alike, outside the permissive-only rule |
| Targets distilled from a closed typed-decision product's API (used by several open decision models) | **excluded** | the product's terms are not permissive; never training data |
| The public "typed-decisions" benchmark | **excluded** | its labels come from that closed product and its licence is not stated |

No public classification set beyond GSM8K is used in the Sprint 759 MVP.

## Stage 01 incorporated material

- The MinHash implementation in `src/nanopipe/data/minhash.py` adapts the
  permutation parameters and signature reduction from
  `src/datatrove/pipeline/dedup/minhash.py` at the datatrove revision in §1.
  It processes bounded blocks and verifies candidates by shingle Jaccard similarity.
- The three training texts under `data/data/` come from the bashy revision in
  §1. They contain the two `examples/quickstart/hello{,_island}.bsh` examples
  and the “Run the demo” excerpt from `examples/quickstart/README.md`.
  The reviewed excerpts contain no machine identifiers or credentials.
- Stage 02 calls the pinned nanochat wrapper and the rustbpe package in the lockfile.
