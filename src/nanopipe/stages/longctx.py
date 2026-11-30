"""Stage 05 (longctx): stepwise context extension with RoPE base change.

Frontier practice grows context in steps (e.g. 2k -> 8k -> 16k) while raising
the RoPE base so long-range rotary angles stay discriminative, and trains
with intra-document masking so packed sequences do not leak attention across
document boundaries. This stage does all three:

- curriculum: sequence lengths [1x, 2x, 4x] the profile SEQ_LEN with the
  profile STEPS split across them (smoke: 2048 -> 4096 -> 8192 training
  lengths; probes reach 8k/16k);
- RoPE: base scaled linearly with the length ratio (100k -> 200k -> 400k at
  4x), rotary cache and sliding windows recomputed per length;
- intra-document masking: half the steps train single-document long
  sequences (one document per sequence, no cross-document attention by
  construction); the other half packs short documents and trains each
  document with its own forward pass and per-document RoPE positions, with
  gradients accumulated into one step -- exactly block-diagonal causal
  attention.

A needle-in-haystack retrieval probe (passcode hidden at several depths in a
long distractor context) is recorded before and after at 4x/8x the base
length (8k/16k on smoke).
"""
from __future__ import annotations

import torch

from nanopipe.core import load_checkpoint, save_checkpoint
from . import eval_nll_acc, extend_context, wsd_decay_train
from .stream import TextStream, TokenStream

#: Length curriculum as multiples of the profile SEQ_LEN.
CURRICULUM_RATIOS = [1, 2, 4]
#: RoPE base at 1x; scaled linearly with the length ratio (NTK-style).
ROPE_BASE_0 = 100000.0
#: Retrieval probe lengths as multiples of the profile SEQ_LEN.
PROBE_RATIOS = [4, 8]
#: Needle insertion depths (fraction of the context length).
PROBE_DEPTHS = [0.25, 0.5, 0.75]

NEEDLE_VALUE = "4721"
NEEDLE_TEXT = f"Remember this: the secret passcode is {NEEDLE_VALUE}."
QUESTION_TEXT = " What is the secret passcode?"


def split_steps(total: int, parts: int) -> list[int]:
    per = [total // parts] * parts
    for i in range(total % parts):
        per[i] += 1
    return per


def pick_windows(stream, batch_size: int, seq_len: int) -> list:
    """Document windows for one per-document step, within the single-document path's token budget.

    Every window's activations stay alive until the summed loss is backpropagated, so the step's peak
    memory follows the total tokens picked. It is capped at batch_size x (seq_len + 1), the same as
    the single-document path (S758 P1, 2026-11-30: picking batch_size x 2 windows unbudgeted ran
    out of CUDA memory at seq_len 8192 once long documents filled the windows). A window not picked
    stays in the stream for the next step, so no text is skipped.
    """
    budget = batch_size * (seq_len + 1)
    picked, used = [], 0
    while len(picked) < max(batch_size * 2, 2) and used + seq_len + 1 <= budget:
        ids, mask = stream.document_window(seq_len + 1)
        picked.append((ids, mask))
        used += len(ids)
    return picked


def build_probe(model, tokenizer, distractor_ids: list[int], context_len: int) -> tuple[dict, dict]:
    """Run the retrieval probe; returns (acc, nll) summaries over depths."""
    device = model.transformer.wte.weight.device
    needle_ids = tokenizer.encode(NEEDLE_TEXT)
    question_ids = tokenizer.encode(QUESTION_TEXT)
    value_ids = tokenizer.encode(" " + NEEDLE_VALUE)
    assert value_ids, "needle value must encode to at least one token"
    first_token = value_ids[0]

    hits = 0
    nlls: list[float] = []
    trials = 0
    for depth in PROBE_DEPTHS:
        room = context_len - len(needle_ids) - len(question_ids)
        if room <= 0:
            continue
        tiled = (distractor_ids * ((room // len(distractor_ids)) + 1))[:room]
        pos = int(depth * room)
        context = tiled[:pos] + needle_ids + tiled[pos:]
        probe = context + question_ids
        input_ids = torch.tensor([probe], dtype=torch.long, device=device)
        model.eval()
        with torch.no_grad():
            logits = model(input_ids)
        model.train()
        if int(logits[0, -1].argmax()) == first_token:
            hits += 1
        # NLL of the value tokens given context + question: input positions
        # 0..L-2 are unsupervised, then each value token is predicted in turn.
        full = probe + value_ids[:-1]
        targets = [-1] * (len(probe) - 1) + value_ids
        nll, _ = eval_nll_acc(
            model,
            torch.tensor([full], dtype=torch.long, device=device),
            torch.tensor([targets], dtype=torch.long, device=device),
        )
        nlls.append(nll)
        trials += 1
    acc = (hits / trials) if trials else float("nan")
    nll = (sum(nlls) / len(nlls)) if nlls else float("nan")
    return {"length": context_len, "depths": list(PROBE_DEPTHS[:trials]), "acc": acc, "nll": nll}


def run_retrieval_probe(model, tokenizer, distractor_ids: list[int], base_len: int) -> list[dict]:
    return [build_probe(model, tokenizer, distractor_ids, base_len * ratio) for ratio in PROBE_RATIOS]


def run(profile: str, seed: int) -> dict:
    from nanopipe.core import profile_values
    from nanopipe.device import resolve_device

    values = profile_values(profile)
    base_len = int(values["SEQ_LEN"])
    batch_size = int(values["BATCH_SIZE"])
    total_steps = max(1, int(values["STEPS"]))
    device = resolve_device(values["DEVICE"])

    model, tokenizer, meta = load_checkpoint("midtrain", profile, device)
    model.to(device)
    n_embd = model.config.n_embd
    lr_start = 3e-4 * (n_embd / 768) ** -0.5
    lr_end = 0.1 * lr_start

    bos = tokenizer.get_bos_token_id()
    source = TextStream(profile)
    stream = TokenStream(source, lambda text: (tokenizer.encode(text, prepend=bos), None))
    # A separate bounded probe sample never advances the training cursor.
    probe_source = TextStream(profile)
    distractor_ids = tokenizer.encode(probe_source.next()) or [bos]

    probe_before = run_retrieval_probe(model, tokenizer, distractor_ids, base_len)

    per_length_steps = split_steps(total_steps, len(CURRICULUM_RATIOS))
    curriculum: list[dict] = []
    # Global path alternation across curriculum lengths (defined outside the
    # loop: redefining it per length would restart the parity every time).
    path_calls = 0
    all_losses: list[float] = []
    tokens_trained = 0
    single_doc_sequences = 0
    per_doc_forwards = 0

    for ratio, steps in zip(CURRICULUM_RATIOS, per_length_steps):
        seq_len = base_len * ratio
        rope_base = ROPE_BASE_0 * ratio
        extend_context(model, seq_len, rope_base)
        entry = {"seq_len": seq_len, "rope_base": rope_base, "steps": steps}

        def compute_loss(step: int, seq_len=seq_len) -> torch.Tensor:
            nonlocal tokens_trained, single_doc_sequences, per_doc_forwards, path_calls
            # Alternate paths on a global counter so every curriculum length
            # exercises both paths even when it runs a single step.
            single_doc = (path_calls % 2 == 0)
            path_calls += 1
            if single_doc:
                # Single-document long sequences: no cross-doc attention possible.
                losses = []
                for _ in range(batch_size):
                    ids, _ = stream.document_window(seq_len + 1)
                    inputs = torch.tensor([ids[:-1]], dtype=torch.long, device=device)
                    targets = torch.tensor([ids[1:]], dtype=torch.long, device=device)
                    losses.append(model(inputs, targets))
                    tokens_trained += inputs.numel()
                single_doc_sequences += batch_size
                return sum(losses) / len(losses)
            # Each segment is forwarded independently; never discard a document tail.
            picked = pick_windows(stream, batch_size, seq_len)
            loss_sum = None
            count = 0
            for ids, mask in picked:
                if len(ids) < 2:
                    continue
                seq = ids[: seq_len + 1]
                inputs = torch.tensor([seq[:-1]], dtype=torch.long, device=device)
                if mask is None:
                    targets = torch.tensor([seq[1:]], dtype=torch.long, device=device)
                else:
                    row = torch.tensor([mask[: len(seq)]], dtype=torch.bool, device=device)
                    targets = torch.tensor([seq[1:]], dtype=torch.long, device=device)
                    targets[~row[:, 1:]] = -1
                tokens_trained += int(inputs.numel())
                per_doc_forwards += 1
                count += 1
                part = model(inputs, targets)
                loss_sum = part if loss_sum is None else loss_sum + part
            if loss_sum is None or count == 0:
                inputs, targets = stream.batch(seq_len, 1)
                tokens_trained += int(inputs.numel())
                return model(inputs.to(device), targets.to(device))
            return loss_sum / count

        losses, _, _ = wsd_decay_train(model, compute_loss, steps, lr_start, lr_end, seed + ratio,
                                     phase=f"seq_len={seq_len}")
        entry["train_loss_mean"] = sum(losses) / len(losses) if losses else float("nan")
        all_losses.extend(losses)
        curriculum.append(entry)

    final_len = base_len * CURRICULUM_RATIOS[-1]
    probe_after = run_retrieval_probe(model, tokenizer, distractor_ids, base_len)

    out_meta = dict(meta)
    out_meta["model_config"] = dict(meta["model_config"])
    out_meta["model_config"]["sequence_len"] = final_len
    out_meta["stage_history"] = list(meta.get("stage_history", [])) + ["longctx"]
    out_meta["longctx"] = {"curriculum": curriculum, "rope_base_0": ROPE_BASE_0}
    save_checkpoint("longctx", profile, model, out_meta)

    def mean_nll(rows: list[dict]) -> float:
        vals = [r["nll"] for r in rows if r["nll"] == r["nll"]]
        return sum(vals) / len(vals) if vals else float("nan")

    def mean_acc(rows: list[dict]) -> float:
        vals = [r["acc"] for r in rows if r["acc"] == r["acc"]]
        return sum(vals) / len(vals) if vals else float("nan")

    result = {
        "trained_steps": total_steps,
        "batch_size": batch_size,
        "base_seq_len": base_len,
        "final_seq_len": final_len,
        "tokens_trained": tokens_trained,
        "lr_start": lr_start,
        "lr_end": lr_end,
        "schedule": "wsd-decay-linear",
        "rope_base_start": ROPE_BASE_0,
        "rope_base_end": ROPE_BASE_0 * CURRICULUM_RATIOS[-1],
        "curriculum": curriculum,
        "intra_doc_masking": "block-diagonal: single-doc sequences plus per-document forwards with gradient accumulation",
        "single_doc_sequences": single_doc_sequences,
        "per_doc_forwards": per_doc_forwards,
        "train_loss_first": all_losses[0] if all_losses else float("nan"),
        "train_loss_last": all_losses[-1] if all_losses else float("nan"),
        "retrieval_probe": {
            "lengths": [base_len * r for r in PROBE_RATIOS],
            "depths": list(PROBE_DEPTHS),
            "acc_before": mean_acc(probe_before),
            "acc_after": mean_acc(probe_after),
            "nll_before": mean_nll(probe_before),
            "nll_after": mean_nll(probe_after),
            "before": probe_before,
            "after": probe_after,
        },
    }
    if profile != "tiny":
        result["epochs"] = source.epochs
    return result


def run_stage(*, profile, seed, device, input_path, values, metrics):
    metrics.update(run(profile, seed))
