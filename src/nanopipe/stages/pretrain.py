"""Train the pinned nanochat GPT to the stable-phase WSD boundary.

Muon's Newton-Schulz update is adapted from nanochat and modded-nanogpt
(MIT; revisions in THIRD_PARTY.md). Model and checkpoint code is imported.
"""
from __future__ import annotations

import json
from dataclasses import asdict
import hashlib
import os
import time

import torch

from nanopipe.core import (UsageError, act, controlled, checkpoint_dir, data_dir, load_checkpoint,
                           profile_values, save_checkpoint, stage_run, tokenizer_dir)
from nanopipe.core import progress as report_progress  # `progress` here is the resume state
from nanopipe.device import compute_dtype, resolve_device
from .stream import TextStream, TokenStream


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


def _tokens(profile, tokenizer, state=None):
    texts = TextStream(profile, state["texts"] if state else None)
    return TokenStream(texts, lambda text: (tokenizer.encode(text), None), state)


def _fingerprint(profile, values, seed):
    """Content identity, independent of the location used to restore a run."""
    digest = hashlib.sha256()
    settings = {k: v for k, v in values.items()
                if k.startswith(("PRETRAIN_", "MODEL_")) or k in
                ("DEPTH", "SEQ_LEN", "BATCH_SIZE", "STEPS", "DEVICE")}
    settings.pop("PRETRAIN_CKPT_EVERY", None)
    digest.update(json.dumps([settings, seed], sort_keys=True).encode())
    directory = data_dir(profile)
    manifest = directory / "manifest.json"
    paths = [manifest, tokenizer_dir(profile) / "tokenizer.pkl"]
    paths += [directory / name for name in json.loads(manifest.read_text()).get("shards", [])]
    for path in paths:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def _save_progress(path, payload):
    """Replace a complete checkpoint atomically, retaining the previous on failure."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    with temporary.open("wb") as handle:
        torch.save(payload, handle)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def _model(profile: str, values: dict, device, progress=None):
    from nanopipe.core import _prepare_loader
    from nanopipe.source import ensure_source
    ensure_source()
    from nanochat.gpt import GPT, GPTConfig
    from nanochat.tokenizer import get_tokenizer
    _prepare_loader(profile)
    path = checkpoint_dir("pretrain", profile)
    if progress is None and path.is_dir() and list(path.glob("model_*.pt")):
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
    if progress is not None:
        config = GPTConfig(**progress["meta"]["model_config"])
    with torch.device("meta"):
        model = GPT(config)
    model.to_empty(device=device)
    model.init_weights()
    return model, tokenizer, progress["meta"] if progress else {"model_config": asdict(config)}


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
    fingerprint = _fingerprint(profile, values, seed)
    # Resumable progress lives beside the checkpoint, never inside ckpt/ (that
    # folder holds only the exported model files the later stages load).
    progress_path = checkpoint_dir("pretrain", profile).parent / ".resume" / "training.pt"
    progress = None
    if progress_path.is_file():
        progress = torch.load(progress_path, map_location="cpu", weights_only=False)
        if progress["fingerprint"] != fingerprint:
            raise UsageError("pretrain: checkpoint inputs changed; use a fresh run directory")
    model, tokenizer, meta = _model(profile, values, device, progress)
    if progress:
        model.load_state_dict(progress["model"])
    model.train()
    seq_len = min(int(values["SEQ_LEN"]), model.config.sequence_len)
    batch_size = int(values.get("PRETRAIN_MICRO_BATCH", values["BATCH_SIZE"]))
    steps = int(values.get("PRETRAIN_STEPS", values["STEPS"]))
    warmup = int(values.get("PRETRAIN_WARMUP_STEPS", max(1, steps // 10)))
    if min(seq_len, batch_size, steps, warmup) < 1:
        raise UsageError("pretrain: sequence, batch, steps and warmup must be positive")
    every = int(values.get("PRETRAIN_CKPT_EVERY", "1000"))
    if every < 1:
        raise UsageError("pretrain: checkpoint interval must be positive")
    tokens = _tokens(profile, tokenizer, progress["data"] if progress else None)
    matrix = [p for p in model.transformer.h.parameters() if p.ndim == 2]
    matrix_ids = {id(p) for p in matrix}
    other = [p for p in model.parameters() if id(p) not in matrix_ids]
    if not matrix or not other:
        raise UsageError("pretrain: expected Muon matrices and AdamW parameters")
    muon_lr = float(values.get("PRETRAIN_MUON_LR", "0.02"))
    adamw_lr = float(values.get("PRETRAIN_ADAMW_LR", "0.003"))
    muon = Muon(matrix, lr=muon_lr)
    adamw = torch.optim.AdamW(other, lr=adamw_lr, weight_decay=0.01)
    start_step = 0
    if progress:
        muon.load_state_dict(progress["muon"])
        adamw.load_state_dict(progress["adamw"])
        start_step = progress["step"]
        torch.set_rng_state(progress["rng"])
        if device.type == "cuda":
            torch.cuda.set_rng_state_all(progress["cuda_rng"])
    started = time.perf_counter()
    with stage_run("pretrain", profile, seed, input_path, device.type) as metrics:
        probe_x, probe_y = _tokens(profile, tokenizer).batch(seq_len, batch_size, device)
        with torch.no_grad():
            initial_loss = float(model(probe_x, probe_y))
        if progress:
            initial_loss = progress["initial_loss"]
        loss = torch.tensor(progress["loss"] if progress else initial_loss)
        elapsed_before = progress["elapsed"] if progress else 0.0
        for step in range(start_step, steps):
            multiplier = warmup_stable_multiplier(step, warmup)
            muon.param_groups[0]["lr"] = muon_lr * multiplier
            adamw.param_groups[0]["lr"] = adamw_lr * multiplier
            x, y = tokens.batch(seq_len, batch_size, device)
            muon.zero_grad(set_to_none=True)
            adamw.zero_grad(set_to_none=True)
            loss = model(x, y)
            if not torch.isfinite(loss):
                raise RuntimeError("pretrain: non-finite loss")
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            muon.step()
            adamw.step()
            control = report_progress(step + 1, steps, loss)

            def save(done=step + 1, loss=loss):
                _save_progress(progress_path, {
                    "fingerprint": fingerprint, "model": model.state_dict(), "meta": meta,
                    "muon": muon.state_dict(), "adamw": adamw.state_dict(),
                    "step": done, "data": tokens.state_dict(),
                    "rng": torch.get_rng_state(),
                    "cuda_rng": torch.cuda.get_rng_state_all() if device.type == "cuda" else [],
                    "initial_loss": initial_loss, "loss": float(loss.detach()),
                    "elapsed": elapsed_before + time.perf_counter() - started,
                })
            # A pause or stop saves the resume point after this step and leaves; resume continues from it.
            act(control, save)
            if (step + 1) % every == 0 or step + 1 == steps:
                save()
        if device.type == "cuda":
            torch.cuda.synchronize()
        with torch.no_grad():
            final_loss = float(model(probe_x, probe_y))
        elapsed = elapsed_before + time.perf_counter() - started
        meta = dict(meta, pretrain_step=steps, schedule_phase="stable_end", epochs=tokens.texts.epochs)
        save_checkpoint("pretrain", profile, model, meta)
        metrics.update({"initial_loss": initial_loss, "final_loss": final_loss,
                        "train_loss": float(loss.detach()), "steps": steps,
                        "tokens": steps * batch_size * seq_len,
                        "tokens_per_s": steps * batch_size * seq_len / max(elapsed, 1e-9),
                        "warmup_steps": warmup, "stable_steps": max(0, steps - warmup),
                        "schedule_phase": "stable_end", "optimizer": "Muon+AdamW",
                        "attention": "SDPA", "dtype": str(compute_dtype(device)).removeprefix("torch."),
                        "modded_nanogpt_tricks": 0})
        if profile != "tiny":
            metrics["epochs"] = tokens.texts.epochs
    return metrics


@controlled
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
