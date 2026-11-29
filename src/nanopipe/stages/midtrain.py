"""Stage 04 (midtrain): the WSD decay phase on an up-weighted domain mix.

Frontier practice anneals on code/math/STEM-heavy data during the decay phase
of the learning-rate schedule. The nanopipe version continues the pretrain
checkpoint with a decaying learning rate on a mix up-weighting code, bash,
Bash#, chat-template and tool-call tokens:

- code / bash / bashsharp: shard texts bucketed by keyword, plain LM loss;
- chat: texts rendered through nanochat's own conversation template
  (``<|user_start|>`` / ``<|assistant_start|>`` ...), loss on assistant tokens;
- tool: texts rendered as an assistant Python tool call plus tool output
  (``<|python_start|>`` / ``<|output_start|>`` ...), loss on the call.

Training traverses source rows in manifest order without replacement. Chat/tool
templates follow the target proportions; plain-text domain counts reflect the
actual corpus rather than resampling a fixed pool.

A held-out CORE probe (LM loss and next-token accuracy on unseen shard rows)
is recorded before and after, alongside the training losses and the realised
mix. The full stage-00 CORE suite runs separately in S13.
"""
from __future__ import annotations

import torch

from nanopipe.core import load_checkpoint, save_checkpoint
from . import eval_nll_acc, pack_rows, plain_docs, wsd_decay_train
from .stream import TextStream, TokenStream

#: Target domain weights for the decay-phase mix (smoke and real runs).
MIX_WEIGHTS = {"code": 0.30, "bash": 0.20, "bashsharp": 0.15, "chat": 0.20, "tool": 0.15}

CODE_KEYS = ("def ", "import ", "program", "pipeline", "function", "token", "model", "class ", "```")
BASH_KEYS = ("bash", "shell", "command", "$ ", "test", "run")
BASHSHARP_KEYS = ("bash#", "bashsharp", "shapeware", "conform")


def bucket(text: str, index: int) -> str:
    lowered = text.lower()
    if any(key in lowered for key in BASHSHARP_KEYS):
        return "bashsharp"
    if any(key in lowered for key in BASH_KEYS):
        return "bash"
    if any(key in lowered for key in CODE_KEYS):
        return "code"
    # Keyword-free rows still join the mix via round-robin fallback.
    return ["code", "bash", "bashsharp"][index % 3]


def build_mix_docs(tokenizer, texts: list[str], seed: int) -> tuple[list[tuple[list[int], list[int] | None]], dict[str, int]]:
    """Sample the up-weighted mix; returns docs and realised bucket counts."""
    bos = tokenizer.get_bos_token_id()
    buckets: dict[str, list[str]] = {"code": [], "bash": [], "bashsharp": [], "chat": [], "tool": []}
    for i, text in enumerate(texts):
        buckets[bucket(text, i)].append(text)
    for name, rows in buckets.items():
        if not rows:
            buckets[name] = list(texts)
    # Chat and tool buckets reuse the whole pool through templates.
    buckets["chat"] = list(texts)
    buckets["tool"] = list(texts)

    total_docs = 64
    counts = {name: max(1, round(weight * total_docs)) for name, weight in MIX_WEIGHTS.items()}
    rng = torch.Generator().manual_seed(seed)
    docs: list[tuple[list[int], list[int] | None]] = []
    realised: dict[str, int] = {}
    for name, count in counts.items():
        rows = buckets[name]
        realised[name] = 0
        for _ in range(count):
            text = rows[int(torch.randint(len(rows), (1,), generator=rng))]
            if name in ("code", "bash", "bashsharp"):
                ids = tokenizer.encode(text, prepend=bos)
                docs.append((ids, None))
            elif name == "chat":
                conversation = {"messages": [
                    {"role": "user", "content": f"Explain this in one sentence: {text}"},
                    {"role": "assistant", "content": text},
                ]}
                ids, mask = tokenizer.render_conversation(conversation)
                docs.append((ids, mask))
            else:  # tool
                conversation = {"messages": [
                    {"role": "user", "content": f"Run a check on this: {text}"},
                    {"role": "assistant", "content": [
                        {"type": "text", "text": "I will run a check."},
                        {"type": "python", "text": f"print({text!r})"},
                        {"type": "python_output", "text": text},
                    ]},
                ]}
                ids, mask = tokenizer.render_conversation(conversation)
                docs.append((ids, mask))
            realised[name] += 1
    return docs, realised


def build_probe_docs(tokenizer, texts: list[str]) -> list[tuple[list[int], list[int] | None]]:
    bos = tokenizer.get_bos_token_id()
    return plain_docs([tokenizer.encode(t, prepend=bos) for t in texts])


def run(profile: str, seed: int) -> dict:
    from nanopipe.core import profile_values
    from nanopipe.device import resolve_device

    values = profile_values(profile)
    seq_len = int(values["SEQ_LEN"])
    batch_size = int(values["BATCH_SIZE"])
    steps = max(1, int(values["STEPS"]))
    device = resolve_device(values["DEVICE"])

    model, tokenizer, meta = load_checkpoint("pretrain", profile, device)
    model.to(device)
    n_embd = model.config.n_embd
    # Decay-phase LR scaled like nanochat's AdamW groups (proportional to 1/sqrt(d)).
    lr_start = 3e-4 * (n_embd / 768) ** -0.5
    lr_end = 0.1 * lr_start

    source = TextStream(profile)
    split = max(1, int(source.stop * 0.9))
    if split == source.stop:
        raise ValueError("midtrain: need at least two rows for a held-out probe")
    held_source = TextStream(profile, start=split)
    held_texts = [held_source.next() for _ in range(min(32, held_source.stop - split))]
    source = TextStream(profile, stop=split)
    # Weighted template schedule, but each source row is consumed once in order.
    schedule = [name for name, weight in MIX_WEIGHTS.items()
                for _ in range(max(1, round(weight * 64)))]
    order = torch.randperm(len(schedule), generator=torch.Generator().manual_seed(seed)).tolist()
    schedule = [schedule[i] for i in order]
    realised = dict.fromkeys(MIX_WEIGHTS, 0)
    document_index = 0

    def encode(text):
        nonlocal document_index
        name = schedule[document_index % len(schedule)]
        document_index += 1
        if name in ("code", "bash", "bashsharp"):
            name = bucket(text, document_index - 1)
        realised[name] += 1
        if name in ("code", "bash", "bashsharp"):
            return tokenizer.encode(text, prepend=tokenizer.get_bos_token_id()), None
        if name == "chat":
            content = text
        else:
            content = [{"type": "text", "text": "I will run a check."},
                       {"type": "python", "text": f"print({text!r})"},
                       {"type": "python_output", "text": text}]
        return tokenizer.render_conversation({"messages": [
            {"role": "user", "content": f"Explain or check this: {text}"},
            {"role": "assistant", "content": content}]})

    stream = TokenStream(source, encode)

    probe_docs = build_probe_docs(tokenizer, held_texts)
    probe_rng = torch.Generator().manual_seed(seed + 1)
    probe_inputs, probe_targets = pack_rows(probe_docs, seq_len, min(4, batch_size + 1), probe_rng)
    probe_inputs = probe_inputs.to(device)
    probe_targets = probe_targets.to(device)
    nll_before, acc_before = eval_nll_acc(model, probe_inputs, probe_targets)

    def compute_loss(step: int) -> torch.Tensor:
        inputs, targets = stream.batch(seq_len, batch_size)
        while not bool(targets.ne(-1).any()):
            inputs, targets = stream.batch(seq_len, batch_size)
        return model(inputs.to(device), targets.to(device))

    losses, first_loss, last_loss = wsd_decay_train(model, compute_loss, steps, lr_start, lr_end, seed)

    nll_after, acc_after = eval_nll_acc(model, probe_inputs, probe_targets)

    out_meta = dict(meta)
    out_meta["stage_history"] = list(meta.get("stage_history", [])) + ["midtrain"]
    out_meta["midtrain"] = {"mix_weights": MIX_WEIGHTS, "lr_start": lr_start, "lr_end": lr_end}
    save_checkpoint("midtrain", profile, model, out_meta)

    tokens_trained = steps * batch_size * seq_len
    total = sum(realised.values())
    mix_realised = {name: count / total for name, count in realised.items()}
    result = {
        "trained_steps": steps,
        "batch_size": batch_size,
        "seq_len": seq_len,
        "tokens_trained": tokens_trained,
        "lr_start": lr_start,
        "lr_end": lr_end,
        "schedule": "wsd-decay-linear",
        "mix_weights": dict(MIX_WEIGHTS),
        "mix_realised": mix_realised,
        "mix_counts": realised,
        "train_loss_first": first_loss,
        "train_loss_last": last_loss,
        "train_loss_mean": sum(losses) / len(losses) if losses else float("nan"),
        "core_probe": {
            "heldout_docs": len(held_texts),
            "nll_before": nll_before,
            "nll_after": nll_after,
            "acc_before": acc_before,
            "acc_after": acc_after,
        },
    }
    if profile != "tiny":
        result["epochs"] = source.epochs
    return result


def run_stage(*, profile, seed, device, input_path, values, metrics):
    metrics.update(run(profile, seed))
