"""Train the pinned nanochat GPT to the stable-phase WSD boundary.

Muon's Newton-Schulz update is adapted from nanochat and modded-nanogpt
(MIT; revisions in THIRD_PARTY.md). Model and checkpoint code is imported.
"""
from __future__ import annotations

import json
from dataclasses import asdict
import sys
import time

import pyarrow.parquet as pq
import torch

from nanopipe.core import (UsageError, checkpoint_dir, data_dir, load_checkpoint, profile_values,
                           save_checkpoint, stage_run, tokenizer_dir)
from nanopipe.device import compute_dtype, resolve_device


def warmup_stable_multiplier(step: int, warmup_steps: int) -> float:
    """Stage 03 stops before the decay owned by stage 04."""
    return min(1.0, (step + 1) / max(1, warmup_steps))


@torch.no_grad()
def _orthogonalize(update: torch.Tensor) -> torch.Tensor:
    x = update.float()
    transpose = x.shape[0] > x.shape[1]
    if transpose:
        x = x.T
    x = x / (x.norm() + 1e-7)
    for _ in range(5):
        a = x @ x.T
        x = 3.4445 * x - 4.7750 * (a @ x) + 2.0315 * (a @ a @ x)
    return x.T if transpose else x


class Muon(torch.optim.Optimizer):
    """Single-process Muon for hidden matrices; AdamW handles other weights."""

    def __init__(self, params, lr: float, momentum: float = 0.9):
        super().__init__(params, {"lr": lr, "momentum": momentum})

    @torch.no_grad()
    def step(self):
        for group in self.param_groups:
            for p in group["params"]:
                if p.grad is None:
                    continue
                state = self.state[p]
                if "momentum" not in state:
                    state["momentum"] = torch.zeros_like(p)
                state["momentum"].lerp_(p.grad, 1 - group["momentum"])
                update = p.grad.lerp(state["momentum"], group["momentum"])
                p.add_(_orthogonalize(update).to(p.dtype), alpha=-group["lr"])


def _tokens(profile: str, tokenizer, seq_len: int, batch_size: int, device):
    manifest = json.loads((data_dir(profile) / "manifest.json").read_text(encoding="utf-8"))
    shards = manifest.get("shards", [])
    if not shards:
        raise UsageError("pretrain: data manifest has no shards")
    ids: list[int] = []
    minimum = seq_len * batch_size * 8 + 1
    for shard in shards:
        path = data_dir(profile) / shard
        if not path.is_file():
            raise UsageError(f"pretrain: missing data shard: {path}")
        for batch in pq.ParquetFile(path).iter_batches(batch_size=64, columns=["text"]):
            for value in batch.column(0).to_pylist():
                if value:
                    ids.extend(tokenizer.encode(value))
            if len(ids) >= minimum:
                break
        if len(ids) >= minimum:
            break
    if len(ids) < seq_len + 2:
        raise UsageError("pretrain: too few training tokens")
    return torch.tensor(ids, dtype=torch.long, device=device)


def _batch(tokens, seq_len: int, batch_size: int, step: int):
    width = seq_len + 1
    starts = [(step * batch_size + i) * seq_len % (len(tokens) - width + 1)
              for i in range(batch_size)]
    windows = torch.stack([tokens[start:start + width] for start in starts])
    return windows[:, :-1], windows[:, 1:]


def _model(profile: str, values: dict, device):
    from nanopipe.core import _prepare_loader
    from nanopipe.source import ensure_source
    ensure_source()
    from nanochat.gpt import GPT, GPTConfig
    from nanochat.tokenizer import get_tokenizer
    _prepare_loader(profile)
    path = checkpoint_dir("pretrain", profile)
    if path.is_dir() and list(path.glob("model_*.pt")):
        return load_checkpoint("pretrain", profile, device)
    tokenizer = get_tokenizer()
    depth = int(values["DEPTH"])
    width = int(values.get("MODEL_WIDTH", depth * 32))
    heads = int(values.get("MODEL_HEADS", max(1, width // 64)))
    if width % heads or (width // heads) % 2:
        raise UsageError("pretrain: model width must divide into even head dimensions")
    config = GPTConfig(sequence_len=int(values["SEQ_LEN"]),
                       vocab_size=tokenizer.get_vocab_size(), n_layer=depth,
                       n_head=heads, n_kv_head=heads, n_embd=width,
                       window_pattern="L")
    with torch.device("meta"):
        model = GPT(config)
    model.to_empty(device=device)
    model.init_weights()
    return model, tokenizer, {"model_config": asdict(config)}


def train(profile: str, seed: int | None = None) -> dict:
    values = profile_values(profile)
    seed = int(values["SEED"]) if seed is None else seed
    device = resolve_device(values["DEVICE"])
    input_path = tokenizer_dir(profile)
    if not (input_path / "tokenizer.pkl").is_file() or not (data_dir(profile) / "manifest.json").is_file():
        raise UsageError("pretrain: missing tokenizer or data input")
    torch.manual_seed(seed)
    if device.type == "cuda":
        torch.cuda.reset_peak_memory_stats()
    model, tokenizer, meta = _model(profile, values, device)
    model.train()
    seq_len = min(int(values["SEQ_LEN"]), model.config.sequence_len)
    batch_size = int(values.get("PRETRAIN_MICRO_BATCH", values["BATCH_SIZE"]))
    steps = int(values.get("PRETRAIN_STEPS", values["STEPS"]))
    warmup = int(values.get("PRETRAIN_WARMUP_STEPS", max(1, steps // 10)))
    if min(seq_len, batch_size, steps, warmup) < 1:
        raise UsageError("pretrain: sequence, batch, steps and warmup must be positive")
    tokens = _tokens(profile, tokenizer, seq_len, batch_size, device)
    matrix = [p for p in model.transformer.h.parameters() if p.ndim == 2]
    matrix_ids = {id(p) for p in matrix}
    other = [p for p in model.parameters() if id(p) not in matrix_ids]
    if not matrix or not other:
        raise UsageError("pretrain: expected Muon matrices and AdamW parameters")
    muon_lr = float(values.get("PRETRAIN_MUON_LR", "0.02"))
    adamw_lr = float(values.get("PRETRAIN_ADAMW_LR", "0.003"))
    muon = Muon(matrix, lr=muon_lr)
    adamw = torch.optim.AdamW(other, lr=adamw_lr, weight_decay=0.01)
    started = time.perf_counter()
    with stage_run("pretrain", profile, seed, input_path, device.type) as metrics:
        probe_x, probe_y = _batch(tokens, seq_len, batch_size, 0)
        with torch.no_grad():
            initial_loss = float(model(probe_x, probe_y))
        for step in range(steps):
            multiplier = warmup_stable_multiplier(step, warmup)
            muon.param_groups[0]["lr"] = muon_lr * multiplier
            adamw.param_groups[0]["lr"] = adamw_lr * multiplier
            x, y = _batch(tokens, seq_len, batch_size, step)
            muon.zero_grad(set_to_none=True)
            adamw.zero_grad(set_to_none=True)
            loss = model(x, y)
            if not torch.isfinite(loss):
                raise RuntimeError("pretrain: non-finite loss")
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            muon.step()
            adamw.step()
        if device.type == "cuda":
            torch.cuda.synchronize()
        with torch.no_grad():
            final_loss = float(model(probe_x, probe_y))
        elapsed = time.perf_counter() - started
        meta = dict(meta, pretrain_step=steps, schedule_phase="stable_end")
        save_checkpoint("pretrain", profile, model, meta)
        metrics.update({"initial_loss": initial_loss, "final_loss": final_loss,
                        "train_loss": float(loss), "steps": steps,
                        "tokens": steps * batch_size * seq_len,
                        "tokens_per_s": steps * batch_size * seq_len / max(elapsed, 1e-9),
                        "warmup_steps": warmup, "stable_steps": max(0, steps - warmup),
                        "schedule_phase": "stable_end", "optimizer": "Muon+AdamW",
                        "attention": "SDPA", "dtype": str(compute_dtype(device)).removeprefix("torch."),
                        "modded_nanogpt_tricks": 0})
    return metrics


def run(profile: str, seed: int | None = None) -> int:
    try:
        train(profile, seed)
        return 0
    except (UsageError, ValueError, RuntimeError, FileNotFoundError, ImportError, OSError) as exc:
        __import__("nanopipe.core", fromlist=["report_error"]).report_error(exc)
        return 2


def run_stage(profile, seed, device, input_path, values, metrics):
    """Shared dispatcher hook; the standalone Bash# entry uses ``run``."""
    metrics.update(train(profile, seed))
