# Follow-up plan: a typed-decision ("System One") stage

Status: backlog, planning only (filed 2026-11-29). Nothing here runs before the owner reviews it.

## What a typed-decision model is

A typed-decision model answers a typed question about a state in **one forward pass, without generating
text**. The answer is a calibrated probability:

- **choice**: pick one option from a fixed set, with a probability per option;
- **score**: rate on ordered, described levels (the score is the probability-weighted level);
- **yes/no**: the probability that a statement is true (called "noul", short for Bernoulli, by the closed
  product that made the pattern popular).

The fast, cheap, calibrated answer sits beside a slower generative model, which handles the cases the
decision model is unsure of (an act-or-escalate threshold).

## Open, permissive state of the art (read 2026-11-29)

| Source | Licence | What it shows |
|---|---|---|
| Rastogi, "Small Heads, Strong Decisions", arXiv 2611.15592 | CC BY 4.0 (paper) | Controlled study on a Qwen3-0.6B decoder: five readouts land within 1 point (81-82% in domain); a 0.53M-parameter **cosine head** over last-token pooled question and option spans is enough. Scale matters more than the head (0.6B -> 4B: +4 in domain, +11 held out). Causal attention with last-token pooling beats bidirectional. Base checkpoints tie instruct ones. Soft cross-entropy, then post-hoc temperature per question type. Trains on public sets only. |
| Li & Wang, "Jeva: System One Models from First Principles", arXiv 2610.18773 | CC BY 4.0 (paper) | Qwen3.5-4B + LoRA, one decision layer, separate null (coverage) gate; loss = coverage BCE + candidate CE; teacher labels kept only when they agree with gold under two option orders; 0 decision flips under option permutation. |
| Laya, github.com/NandhaKishorM/laya | Apache-2.0 (code; weights declared Apache-2.0) | Encoder backbone (ModernBERT-large 421M) with option-marker scorer and act/escalate head; per (type, option count) temperature calibration (ECE 0.47 -> 0.08). Its RL-on-proper-scoring-rules loss measured no gain over soft cross-entropy in its own notes. |
| system-one, github.com/mpuig/system-one | MIT (code; weights keep the base model's licence) | Decoder + LoRA on Qwen3-0.6B (77.6%, ECE 0.049 in family); lists a SmolLM2-135M backbone with no reported score. |
| receptron/laya | MIT | Node/ONNX runtime for a Laya checkpoint (inference only): shows the export path. |

**Excluded:** training targets distilled from the closed product's API (several open models use them; that
product's terms are not permissive), and the public "typed-decisions" benchmark, whose labels come from that
product and whose licence is not stated. We build our own labels.

## Does it fit nanopipe

Yes, as a new side stage, the same way `05a-trajectories` is a side stage. Nothing in the core changes.

- **Stage `decide`** (registry entry, `stages/06b-decide.bsh`): reads the SFT checkpoint (or any checkpoint
  via `INIT_FROM`), trains a small decision head and, optionally, LoRA on the backbone; writes a decider
  (head weights, temperatures) plus metrics.json; `DONE` as usual. It does not feed later stages, so every
  ladder rung stays as it is.
- **Swappable by data, not code** (rod, not fish): `DECIDE_IMPL` picks the head (`cosine` default, as
  Rastogi; `marker` as Laya's option-marker scorer), and `DECIDE_BACKBONE` picks the backbone (our own
  checkpoint by default; a permissive external one such as Qwen3-0.6B, Apache-2.0, as the control).
- **CLI**: `nanopipe decide --profile P --json < question.json` returns the typed answer with probabilities
  (same JSON as the stage's eval), so the UI and other tools call the CLI.
- **Our own labels**, from what nanopipe already has:
  - verifier-labelled domain decisions from the sandbox: "does this command do the task?", "is this command
    safe to run?" (yes/no), "which todo status fits this note?" (choice), "how complete is this change?"
    (score);
  - the local teacher (the R0-cleared Qwen3-Coder, Apache-2.0) labels other questions, kept only when it
    agrees with gold under two option orders (as Jeva);
  - public classification sets only where R0 clears them.
- **Close relative already in the pipeline**: the reward model (07-rm) is a scalar head on the SFT backbone;
  `decide` reuses its pooling and training loop.

## Risk

- **Scale.** The smallest tested decoder is 0.6B; our model is about 150M. The papers suggest a small
  backbone underperforms, so the sprint includes the Qwen3-0.6B control and reports both.
- Base models score near chance zero-shot on typed decisions; the ability comes from supervised data, so the
  label set is the real work.
- Calibration must be refit per workload (about 100 labelled decisions per workload in system-one's notes).

## Stories

| ID | Title | Depends on | Acceptance (summary) |
|---|---|---|---|
| D0 | Licence and data record | - | Each code source pinned with licence (Laya Apache-2.0, system-one MIT, papers cited CC BY 4.0); the control backbone's licence; the excluded list (closed-product targets, the typed-decisions benchmark) with reasons |
| D1 | Typed-decision data | D0 | `decisions.jsonl` {state, type, question, options or levels, label, source}: verifier-labelled domain decisions from the sandbox, teacher labels filtered by agreement with gold under two option orders, cleared public sets; a held-out split by workload; decontaminated; tiny committed sample |
| D2 | Stage `decide` + `nanopipe decide` | D1 | Registry side stage `06b-decide`; `DECIDE_IMPL=cosine` (default) and `marker`; soft cross-entropy; temperature per (type, option count) on held-out rows; metrics: accuracy, Brier, ECE (15 bins), flips under option permutation; `nanopipe decide --json`; tiny-profile test; a new shapeware surface `decide` (spec, contract, cert x3, mutate all killed) |
| D3 | Evaluation report | D2, pass 1 | On the pass-1 SFT checkpoint and the Qwen3-0.6B control: accuracy, Brier, ECE and permutation flips per workload; latency per decision; docs/report-decide.md, every non-pass classified. Venue and any spend: owner decision at the time |

Not in MVP: the act-or-escalate head, RL on proper scoring rules, ONNX export and a Node runtime,
multilingual data, serving the decider as a bashy route.
