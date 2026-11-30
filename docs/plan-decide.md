# Follow-up plan: a typed-decision ("System One") stage

Status: owner-reviewed 2026-11-30; rulings below. Filed 2026-11-29.

## Owner rulings (2026-11-30)

- **K4 (`INIT_FROM=hf:<repo>@<rev>`) moved from Sprint 761 into this sprint.** The RM pooling hook works only on
  nanochat checkpoints, so the Qwen3-0.6B control needs K4. Sprint 761 consumes it.
- **The marker head is not in MVP.** `DECIDE_IMPL` stays as the swap key, with `cosine` as its only implementation.
- **D2 is split:** D2a covers the stage, the cosine head, calibration and metrics; D2b covers `nanopipe decide --json`
  and the `decide` surface. Both gate on all 15 existing surfaces, because the registry is a shared layer.
- **Labels are limited to what can be checked.** Each row records `label_source`: sandbox-verified yes/no, cleared
  public sets, or teacher labels kept only when the teacher answers the same under two option orders. The
  agree-with-gold filter applies only where gold exists.
- D3 uses Sprint 758 P1's pass-1 SFT checkpoint and runs in **one cloud session** with 758 J3.
- Workers: claude, codex, muse or agy, as each story suits; claude-opus5.5 conducts, reviews and gates.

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
- **Swappable by data, not code** (rod, not fish): `DECIDE_IMPL` picks the head (`cosine`, as Rastogi, is
  the only MVP implementation; Laya's option-marker scorer is not in MVP), and `DECIDE_BACKBONE` picks the backbone (our own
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
| D1 | Typed-decision data | D0 | `decisions.jsonl` {state, type, question, options or levels, label, label_source, source}: sandbox-verified yes/no, cleared public sets, and teacher labels consistent under two option orders; a held-out split by workload; decontaminated; tiny committed sample |
| K4 | `INIT_FROM` accepts a pinned permissive external base | - | `hf:<repo>@<revision>` with the licence recorded; refuses an unpinned revision or a non-permissive licence; tiny test with a tiny model (moved from Sprint 761) |
| D2a | Stage `decide` | D1, K4 | Registry side stage `06b-decide`; `DECIDE_IMPL=cosine`; soft cross-entropy; temperature per (type, option count) on held-out rows; metrics: accuracy, Brier, ECE (15 bins), flips under option permutation; tiny-profile test; gated on all 15 surfaces |
| D2b | `nanopipe decide` + surface | D2a | `nanopipe decide --json`; a new shapeware surface `decide` (spec, contract, cert x3, mutate all killed) |
| D3 | Evaluation report | D2a, D2b, K4, 758 P1 | On the P1 SFT checkpoint and the Qwen3-0.6B control: accuracy, Brier, ECE and permutation flips per workload; latency per decision; docs/report-decide.md, every non-pass classified; same cloud session as 758 J3; spend asked once P1 has timed the later stages |

Not in MVP: the marker head, the act-or-escalate head, RL on proper scoring rules, ONNX export and a Node runtime,
multilingual data, serving the decider as a bashy route.
