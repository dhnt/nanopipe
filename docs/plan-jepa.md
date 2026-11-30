# Follow-up plan: LLM-JEPA as a swappable stage implementation

Status: backlog, planning only (filed 2026-11-29). Nothing here runs before the owner reviews it.

## What LLM-JEPA is

LLM-JEPA (Huang, LeCun, Balestriero, arXiv 2509.14252; code github.com/galilai-group/llm-jepa, Apache-2.0)
adds an embedding-space term to the usual next-token loss:

    L = CE(next token on Text) + lambda * d( Pred(Enc(Text)), Enc(Code) )

- Two **views** of the same thing: (Text, Code), for example a natural-language request and the regex, SQL or
  shell command that does it. The method needs such pairs; the authors restrict it to data that has them.
- **Enc**: the last layer's hidden state at the last token. **Pred**: the same model with k appended `[PRED]`
  tokens (weights tied; k = 0 is the identity). **d**: cosine distance (L2, MSE and InfoNCE did worse).
- Tuned per task over k in {0..4} and lambda in {0.5, 1, 2, 4}; reported settings include (lambda 1, k 1) and
  (lambda 2, k 3).
- Cost: about 2x a plain fine-tuning step (one extra combined forward pass with an additive attention mask);
  a JEPA-loss dropout rate alpha brings it to (2 - alpha)x. Inference is unchanged.
- Reported gains are mostly on fine-tuning of 1B-8B instruct models (for example NL-RX-SYNTH on a 1B model,
  57.3 -> 71.5). Pretraining from scratch gains are reported as preliminary.

## Does it fit nanopipe

Yes, as the pipeline was built to allow ("rod, not fish"): a stage keeps its contract and gains a second
implementation.

- The registry `stages/stages.yaml` lists `implementations` per stage; `SFT_IMPL=jepa` selects
  `stages/06-sft-jepa.bsh` with no core edit. Its inputs, outputs (checkpoint, metrics.json, DONE) and the
  stages after it stay the same, so RM, DPO, RLVR and the rest run unchanged on a JEPA-tuned checkpoint.
- nanopipe already has natural paired views in its own domain: each verified trajectory is
  (task description, the command or Bash# that solved it), and GSM8K train items are (question, worked answer).
- The model code needs one addition: return the last hidden state at a chosen position (a forward option in
  the stage's fenced Python, not a core change).
- Midtrain or pretrain with JEPA is the same pattern (`MIDTRAIN_IMPL=jepa`), but **not in MVP**: the paper's
  own pretraining results are preliminary and our model is much smaller (about 150M).

## Risk

- Scale: every reported result is at 1B or more. At about 150M the gain may be small or absent; the sprint
  measures it rather than assumes it.
- Pairs: the trajectory set is small at pass-1 size. If it is too small, the pair set is the bottleneck, not
  the loss.
- Two extra hyperparameters (lambda, k); MVP fixes a small grid, no search.

## Stories

| ID | Title | Depends on | Acceptance (summary) |
|---|---|---|---|
| J0 | Licence and data record for LLM-JEPA | - | Code source pinned (commit, Apache-2.0) in THIRD_PARTY.md; the paper is cited, not copied (its text is CC BY-NC-SA); each pair source cleared or excluded (trajectories: ours; GSM8K train: as in R0; NL-RX / Spider only if their terms allow) |
| J1 | Paired-view data for SFT | J0 | A `pairs.jsonl` (text, code, source) built from the trajectories stage and GSM8K train, decontaminated against the eval sets; counts in metrics.json; tiny committed sample for tests |
| J2 | `sft` implementation `jepa` | J1 | `SFT_IMPL=jepa` runs `06-sft-jepa.bsh`: CE + lambda x cosine term, k `[PRED]` tokens, the additive-mask single extra pass, optional JEPA-loss dropout; keys `SFT_JEPA_LAMBDA`, `SFT_JEPA_K`, `SFT_JEPA_DROPOUT`; same outputs as the default SFT; tiny-profile test; shapeware/sft gains a feature and new assertions for the variant (existing assertions unchanged), cert x3 and mutate all killed |
| J3 | A/B comparison on one checkpoint | J2, pass 1 | From the same pass-1 midtrain/longctx checkpoint (INIT_FROM): SFT default vs SFT jepa at 2-3 (lambda, k) settings; domain sets and GSM8K deltas; wall time and cost per variant; report docs/report-jepa.md. Venue and any spend: owner decision at the time |

Not in MVP: JEPA for midtrain or pretrain, a hyperparameter search, the Semantic Tube Prediction variant
(`stp.py`), other embedding losses.
