"""Concrete pipeline stages."""

from __future__ import annotations

import torch

from nanopipe.core import data_dir


def read_texts(profile: str) -> list[str]:
    """Read every ``text`` row from the profile's parquet shards, in order."""
    import pyarrow.parquet as pq

    directory = data_dir(profile)
    shards = sorted(directory.glob("shard_*.parquet"))
    if not shards:
        raise RuntimeError(f"no shards in {directory}")
    texts: list[str] = []
    for shard in shards:
        texts.extend(pq.read_table(shard).column("text").to_pylist())
    if not texts:
        raise RuntimeError(f"no text rows in {directory}")
    return texts


def plain_docs(id_lists: list[list[int]]) -> list[tuple[list[int], None]]:
    """Wrap bare id lists as fully-supervised documents."""
    return [(ids, None) for ids in id_lists]


def pack_rows(
    docs: list[tuple[list[int], list[int] | None]],
    seq_len: int,
    batch_size: int,
    rng: torch.Generator,
) -> tuple[torch.Tensor, torch.Tensor]:
    """Best-fit pack documents into rows, then split into inputs/targets.

    Mirrors the nanochat dataloader convention: documents already carry a
    leading BOS, rows are filled greedily, ``inputs = row[:, :-1]`` and
    ``targets = row[:, 1:]``. A document mask of 1/0 marks supervised tokens;
    unsupervised positions become ``-1`` targets (ignored by the loss).
    """
    row_capacity = seq_len + 1
    pool = [(list(ids), None if mask is None else list(mask)) for ids, mask in docs]
    order = torch.randperm(len(pool), generator=rng).tolist()
    pool = [pool[i] for i in order]
    rows: list[list[int]] = []
    row_masks: list[list[int]] = []
    for _ in range(batch_size):
        if not pool:
            pool = [(list(ids), None if mask is None else list(mask)) for ids, mask in docs]
        row: list[int] = []
        row_mask: list[int] = []
        remaining = row_capacity
        rest: list[tuple[list[int], list[int] | None]] = []
        for ids, mask in pool:
            if 0 < len(ids) <= remaining:
                row.extend(ids)
                row_mask.extend(mask if mask is not None else [1] * len(ids))
                remaining -= len(ids)
            else:
                rest.append((ids, mask))
        while remaining > 0 and rest:
            ids, mask = rest.pop(0)
            take = min(len(ids), remaining)
            row.extend(ids[:take])
            row_mask.extend((mask if mask is not None else [1] * len(ids))[:take])
            remaining -= take
            if len(ids) > take:
                rest.append((ids[take:], None if mask is None else mask[take:]))
        pool = rest
        if len(row) < row_capacity:
            # Cycle the corpus to fill short rows (tiny fixture is small).
            flat = [t for ids, _ in docs for t in ids] or [0]
            i = 0
            while len(row) < row_capacity:
                row.append(flat[i % len(flat)])
                row_mask.append(1)
                i += 1
        rows.append(row[:row_capacity])
        row_masks.append(row_mask[:row_capacity])
    batch = torch.tensor(rows, dtype=torch.long)
    # NOTE: .clone(), not .contiguous(): when batch_size == 1 the size-1 dim
    # makes both slices report as contiguous, so .contiguous() would alias
    # and the -1 scatter into targets would corrupt the shared inputs.
    inputs = batch[:, :-1].clone()
    mask_t = torch.tensor([m[1:] for m in row_masks], dtype=torch.bool)
    targets = batch[:, 1:].clone()
    targets[~mask_t] = -1
    return inputs, targets


@torch.no_grad()
def eval_nll_acc(model, inputs: torch.Tensor, targets: torch.Tensor) -> tuple[float, float]:
    """Mean NLL (over supervised tokens) and next-token accuracy."""
    model.eval()
    logits = model(inputs)
    valid = targets.ne(-1)
    if not bool(valid.any()):
        return float("nan"), float("nan")
    log_probs = torch.nn.functional.log_softmax(logits.float(), dim=-1)
    nll = -log_probs.gather(-1, targets.clamp_min(0).unsqueeze(-1)).squeeze(-1)
    nll = float(nll[valid].mean())
    pred = logits.argmax(dim=-1)
    acc = float((pred[valid] == targets[valid]).float().mean())
    return nll, acc


def wsd_decay_train(
    model,
    compute_loss,
    steps: int,
    lr_start: float,
    lr_end: float,
    seed: int,
    phase: str | None = None,
) -> tuple[list[float], float, float]:
    """Run ``steps`` AdamW steps with linear WSD-style decay to ``lr_end``.

    ``compute_loss(step)`` runs the forward pass and returns a scalar loss
    tensor on the model's device. Returns (per-step losses, first, last).
    """
    import torch.nn.utils as nn_utils

    from nanopipe.core import act, progress

    torch.manual_seed(seed)
    model.train()
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr_start, betas=(0.9, 0.95), weight_decay=0.01)
    losses: list[float] = []
    for step in range(steps):
        frac = (step + 1) / max(steps, 1)
        lr = lr_start + (lr_end - lr_start) * frac
        for group in optimizer.param_groups:
            group["lr"] = lr
        loss = compute_loss(step)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        nn_utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        losses.append(float(loss.detach()))
        control = progress(step + 1, steps, losses[-1], phase=phase)
        act(control)  # no resume point: pause ends as stopped
    first = losses[0] if losses else float("nan")
    last = losses[-1] if losses else float("nan")
    return losses, first, last


def extend_context(model, seq_len: int, rope_base: float):
    """Extend a nanochat GPT to ``seq_len`` with a new RoPE base.

    Updates the config, sliding-window sizes and recomputes the rotary
    embedding cache (which is a non-persistent buffer, so checkpoints saved
    afterwards reload cleanly through the standard checkpoint manager).
    """
    from nanochat.common import COMPUTE_DTYPE

    config = model.config
    config.sequence_len = int(seq_len)
    model.window_sizes = model._compute_window_sizes(config)
    model.rotary_seq_len = int(seq_len) * 10
    head_dim = config.n_embd // config.n_head
    device = model.transformer.wte.weight.device
    cos, sin = model._precompute_rotary_embeddings(model.rotary_seq_len, head_dim, base=float(rope_base), device=device)
    cos = cos.to(COMPUTE_DTYPE)
    sin = sin.to(COMPUTE_DTYPE)
    if "cos" in model._buffers:
        del model._buffers["cos"]
    if "sin" in model._buffers:
        del model._buffers["sin"]
    model.register_buffer("cos", cos, persistent=False)
    model.register_buffer("sin", sin, persistent=False)
    return model
"""Per-stage entry points (one module per stage, named after the stage)."""
