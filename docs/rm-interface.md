# Stage 07 reward model: what stages 08-10 can call

Written by S8 (story `99007cbed53f`, sprint 750) so stages 08 (DPO), 09 (RLVR)
and 10 (agentic RL) can use the reward model without reading stage 07's code.
Everything here is additive to the shared interface contract in
`docs/plan.md` §5a; nothing in §5a changes.

## Calling the reward model

```python
from nanopipe.stages.rm import load_reward_model

model, tokenizer, meta = load_reward_model(profile, device)   # device: "cpu" or "cuda"
rewards = model.score_texts(tokenizer, [(prompt, response), ...])  # list[float], one per pair
```

`score_texts` takes `(prompt, response)` tuples and returns one scalar per
tuple. Higher is better. The scores are comparable within a run — stage 07
trains with trl's `center_rewards_coefficient`, which pins the scale — but they
are not calibrated across runs or profiles, so compare rewards, do not threshold
them.

It runs under `torch.no_grad()` and restores the model's training mode, so it is
safe to call inside a rollout loop. Batch your calls: one call with 64 tuples is
far cheaper than 64 calls.

`meta["reward_model"]` records the spec, the pair provenance, the judge backend,
the held-out pairwise accuracy and the probe pass rates for that checkpoint.
**Read the probe pass rates before you optimise against this reward.** A low
`probe_length_pass_rate` means the reward prefers padding, and a policy
optimised against it will pad.

## Where the files are

```
runs/<profile>/07-rm/ckpt/                the stage-06 SFT policy, byte-identical
runs/<profile>/07-rm/reward/              the reward model
    model_000000.pt, meta_000000.json     backbone, nanochat checkpoint format
    head.pt                               score head, pooling mode, max_len
runs/<profile>/07-rm/pairs_train.jsonl    the pairs trained on
runs/<profile>/07-rm/pairs_heldout.jsonl  the held-out pair set
```

**`ckpt/` is the policy, not the reward model.** Stage 07 trains a reward model;
it does not change the policy. So `nanopipe.core.load_checkpoint("rm", profile)`
returns the SFT weights unchanged, which is what stage 08 wants as its DPO
starting point, and `load_checkpoint` keeps working with `strict=True` because no
reward parameter is ever added to that state dict.

## What stage 06 can hand stage 07

Stage 07 reads two optional files from its input run directory
(`runs/<profile>/06-sft/`) and falls back to the committed seed sets in
`data/rm/` when they are absent, so it is testable before stage 06 lands:

| File | Shape (JSONL) | Fallback |
|---|---|---|
| `06-sft/rm_pairs.jsonl` | `{"id", "prompt", "chosen", "rejected"}` — already ranked, `chosen` passed a verifier and `rejected` did not | `data/rm/pairs_verifier.jsonl` |
| `05a-trajectories/pairs.jsonl` | what S6 actually writes: `{"task_id", "kind", "label_source", "system", "prompt", "chosen": {"messages", ...}, "rejected": {...}}`. Stage 07 flattens it — prompt prefixed with `system`, answer taken from the last `assistant` message — and keeps only `label_source: verifier` rows, so a judge-labelled row is not counted twice | same |
| `06-sft/rm_candidates.jsonl` | `{"id", "prompt", "response_a", "response_b"}` — unranked; stage 07 ranks them with the judge | `data/rm/pairs_candidates.jsonl` |

Both verifier files are read when both exist, and their pairs are merged and
deduped by id. The seed set stands in only when neither exists.

`metrics.json` reports `pairs_from_previous_stage` as 1.0 when stage 06 supplied
the pairs and 0.0 when the seed set did. Ids must be stable across runs: the
train/held-out split is a hash of the id, so a renamed id moves between splits.

## Profile keys

All `RM_*` keys have defaults in `nanopipe.stages.rm.DEFAULTS`, so a profile may
omit any of them. `RM_MAX_LEN` is clamped to the backbone's `sequence_len`.
`RM_JUDGE_BACKEND=local` needs an OpenAI-compatible endpoint already serving
`RM_JUDGE_MODEL`; `rubric` applies the constitution offline and needs no model
(see `src/nanopipe/rm/judge.py`). The constitution itself is committed at
`data/rm/constitution.md`.
