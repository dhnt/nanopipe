"""Reward-model adapter for open-ended tasks.

Open-ended tasks keep a hard outcome gate (the check command) and shape the reward with a
stage-07 score. The adapter prefers the stage-07 module's own loader (S8, duck-typed: an object
with ``score(messages) -> float``). Until that lands, the stage-07 checkpoint is used through a
likelihood proxy: the mean log-likelihood of the assistant tokens under that checkpoint. The
proxy is labelled as such in metrics; it is a stand-in, not a trained reward head.
"""
from __future__ import annotations

import importlib
import math
from typing import Protocol

from ..core import checkpoint_dir, load_checkpoint, stage_dir


class RewardModel(Protocol):
    name: str

    def score(self, messages: list[dict]) -> float: ...


class LikelihoodProxyReward:
    name = "likelihood-proxy"

    def __init__(self, model, tokenizer):
        self.model = model
        self.tokenizer = tokenizer

    def score(self, messages: list[dict]) -> float:
        import torch
        ids, mask = self.tokenizer.render_conversation({"messages": messages})
        if len(ids) < 2 or sum(mask[1:]) == 0:
            return -math.inf
        device = self.model.get_device()
        x = torch.tensor([ids[:-1]], device=device)
        y = torch.tensor([ids[1:]], device=device)
        y[torch.tensor([mask[1:]], device=device) == 0] = -1
        with torch.no_grad():
            nll = self.model(x, y, loss_reduction="none").view(-1)
        valid = (y.view(-1) >= 0)
        return float(-(nll[valid].mean()))


class Stage07Reward:
    """Adapts the stage-07 Bradley-Terry model (`score_texts`) to the message-list scorer protocol."""
    name = "stage07-bradley-terry"

    def __init__(self, model, tokenizer):
        self.model = model
        self.tokenizer = tokenizer

    def score(self, messages: list[dict]) -> float:
        response = next((m["content"] for m in reversed(messages) if m.get("role") == "assistant"), "")
        prompt = "\n".join(m["content"] for m in messages
                           if m.get("role") != "assistant" and isinstance(m.get("content"), str))
        return float(self.model.score_texts(self.tokenizer, [(prompt, response)])[0])


def load_reward_model(profile: str, device: str) -> RewardModel | None:
    try:
        rm_stage = importlib.import_module("nanopipe.stages.rm")
    except ImportError:
        rm_stage = None
    if rm_stage is not None and hasattr(rm_stage, "load_reward_model"):
        from ..core import UsageError
        try:
            loaded = rm_stage.load_reward_model(profile, device)
        except UsageError:
            loaded = None  # no stage-07 reward head yet; fall back below
        if isinstance(loaded, tuple):  # stage 07 API: (RewardModel, tokenizer, meta)
            return Stage07Reward(loaded[0], loaded[1])
        if loaded is not None and hasattr(loaded, "score"):
            return loaded
    if (stage_dir("rm", profile) / "DONE").is_file() and any(checkpoint_dir("rm", profile).glob("model_*.pt")):
        model, tokenizer, _ = load_checkpoint("rm", profile, device)
        return LikelihoodProxyReward(model, tokenizer)
    return None


def group_normalize(scores: list[float]) -> list[float]:
    """Map raw scores within one rollout group to [0, 1] (all equal -> 1.0)."""
    finite = [s for s in scores if math.isfinite(s)]
    if not finite:
        return [0.0] * len(scores)
    lo, hi = min(finite), max(finite)
    if hi - lo < 1e-9:
        return [1.0 if math.isfinite(s) else 0.0 for s in scores]
    return [(s - lo) / (hi - lo) if math.isfinite(s) else 0.0 for s in scores]
