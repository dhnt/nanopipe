"""One deterministic pass of assistant-only SFT followed by preference updates."""
import hashlib
import json
import math
from pathlib import Path
import random

import torch

from . import core
from .core import UsageError
from .stages import dpo, sft


def _mix(profile, seed, values, fresh, history):
    ratio = float(values.get("INCR_REPLAY_RATIO", "0.2"))
    if not 0 <= ratio < 1:
        raise UsageError("INCR_REPLAY_RATIO must be in [0, 1)")
    if not fresh or any(r.get("split", "train") != "train" for r in fresh + history):
        raise UsageError("increment needs fresh training rows and excludes held-out rows")
    if ratio and not history:
        if profile == "tiny":
            path = core.ROOT / "data/sft/tiny_general.jsonl"
        elif values.get("SFT_GENERAL_DATA"):
            path = sft._expand_path(values["SFT_GENERAL_DATA"], profile)
        else:
            raise UsageError("first increment needs SFT_GENERAL_DATA for replay")
        history = [r for r in sft._read_jsonl(path) if r.get("split", "train") == "train"]
        if not history:
            raise UsageError("empty SFT replay pool")
    # Target the requested fraction of the final batch, without replacement.
    count = min(len(history), math.ceil(len(fresh) * ratio / (1 - ratio)))
    rng = random.Random(seed)
    replay = rng.sample(history, count)
    mixed = fresh + replay
    rng.shuffle(mixed)
    return mixed, count


def train(profile, seed, device, values, parent: Path, destination: Path,
          fresh: list[dict], history: list[dict], resume: Path) -> dict:
    mixed, replay_count = _mix(profile, seed, values, fresh, history)
    pairs = [row for row in mixed if "chosen" in row]
    batch = int(values.get("INCR_BATCH_SIZE", values["BATCH_SIZE"]))
    lr = float(values.get("INCR_LEARNING_RATE", values.get("SFT_LEARNING_RATE", 0.001)))
    beta = float(values.get("DPO_BETA", 0.1))
    if batch < 1 or not all(math.isfinite(n) and n > 0 for n in (lr, beta)):
        raise UsageError("increment batch size, learning rate and DPO beta must be positive")

    core.ensure_source()
    from nanochat.checkpoint_manager import build_model, find_last_step, save_checkpoint
    core._prepare_loader(profile)
    torch.manual_seed(seed)
    device = torch.device(device)
    ckpt = str(parent / "ckpt")
    version = find_last_step(ckpt)
    model, tokenizer, meta = build_model(ckpt, version, device, "train")
    reference = build_model(ckpt, version, device, "eval")[0] if pairs else None
    length = min(int(values["SEQ_LEN"]), model.config.sequence_len)
    rendered = sft._render_rows(tokenizer, map(sft.normalize_conversation, mixed), length)
    if len(rendered) != len(mixed):
        raise UsageError("increment: truncated assistant targets, shorten prompts or increase SEQ_LEN")
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0)
    sft_steps = math.ceil(len(rendered) / batch)
    total = sft_steps + math.ceil(len(pairs) / batch)
    # The champion version directory is immutable. Bind a pause to its exact
    # training stream and settings, including the order of sampled replay.
    identity = [profile, seed, str(parent.resolve()), version, str(device), batch, lr, beta, length,
                values.get("INCR_REPLAY_RATIO", "0.2"), len(fresh), mixed]
    fingerprint = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    losses = []
    if resume.is_file():
        state = torch.load(resume, map_location="cpu", weights_only=True)
        if state["fingerprint"] != fingerprint:
            raise UsageError("increment resume inputs changed, restore the original checkpoint and data")
        model.load_state_dict(state["model"])
        optimizer.load_state_dict(state["optimizer"])
        losses = state["losses"]
        torch.set_rng_state(state["rng"])
        if device.type == "cuda":
            torch.cuda.set_rng_state(state["cuda_rng"], device)
        del state

    def save():
        resume.parent.mkdir(parents=True, exist_ok=True)
        temp = resume.with_suffix(".tmp")
        torch.save(dict(fingerprint=fingerprint, losses=losses, model=model.state_dict(),
                        optimizer=optimizer.state_dict(), rng=torch.get_rng_state(),
                        cuda_rng=torch.cuda.get_rng_state(device) if device.type == "cuda" else None), temp)
        temp.replace(resume)

    for step in range(len(losses), total):
        optimizer.zero_grad(set_to_none=True)
        if step < sft_steps:
            start = step * batch
            indices = list(range(start, min(start + batch, len(rendered))))
            inputs, targets, _ = sft._batch(rendered, indices, length, tokenizer.get_bos_token_id(), device)
            loss = model(inputs, targets)
        else:
            start = (step - sft_steps) * batch
            chunk = pairs[start:start + batch]
            ids, labels, valid = dpo._batch_sequences(chunk, tokenizer, device, length)
            if not valid or len(valid) != len(chunk):
                raise UsageError("increment: preference completion truncated or empty")
            if any(chosen == rejected for chosen, _, rejected, _ in valid):
                raise UsageError("increment: indistinguishable preference pair after tokenization")
            with torch.no_grad():
                ref = dpo._policy_logprobs(reference, ids, labels, device)
            loss, _ = dpo.dpo_loss(*dpo._policy_logprobs(model, ids, labels, device), *ref, beta)
        if loss.ndim != 0 or not torch.isfinite(loss):
            raise UsageError("increment: expected a finite scalar training loss")
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0, error_if_nonfinite=True)
        optimizer.step()
        losses.append(float(loss.detach()))
        core.act(core.progress(step + 1, total, losses[-1], phase="sft" if step < sft_steps else "dpo"), save)

    metrics = dict(steps=total, sft_steps=sft_steps, dpo_steps=total - sft_steps,
                   fresh_rows=len(fresh), replay_rows=replay_count, preference_rows=len(pairs),
                   loss_initial=losses[0], loss_final=losses[-1], input_sha256=fingerprint, seed=seed)
    save_checkpoint(str(destination / "ckpt"), 0, model.state_dict(), None,
                    dict(meta, stage="increment", increment=metrics))
    return metrics
