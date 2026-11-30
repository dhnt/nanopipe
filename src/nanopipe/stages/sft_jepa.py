"""Stage 06 `sft`, implementation `jepa` (Sprint 758, story J2): SFT plus an LLM-JEPA embedding term.

Selected with ``SFT_IMPL=jepa`` (``stages/06-sft-jepa.bsh``). Everything the default SFT does is reused
from ``nanopipe.stages.sft``: data, rendering, batches, the CE step, domain eval, checkpoint, metrics.json
and DONE, so every later stage runs unchanged. Each step adds, after the CE backward pass,

    SFT_JEPA_LAMBDA * mean(1 - cosine(Enc(text), Enc(code)))

over a batch of the paired views ``jepa_pairs.jsonl`` that J1's ``build_pairs`` writes into this stage's
run directory at the start of the run. The pairs never enter the CE term, so CE is exactly the default.

Enc(x) is the last layer's hidden state at the last real token (post final norm, the tensor nanochat feeds
to ``lm_head``), read with the reward model's ``lm_head`` pre-hook. MVP (owner ruling): k = 0, the identity
predictor, two ordinary forward passes per batch (text, code); no ``[PRED]`` tokens, no attention mask, no
JEPA-loss dropout. Text and code are BOS-prefixed, truncated to the SFT sequence length and right-padded;
nanochat attention is causal, so the padding cannot reach a real position.

Written from the method description (arXiv 2509.14252, cited); no code is adapted from
galilai-group/llm-jepa.

Profile keys (defaults here; ``SFT_`` keys can be set from the environment):

- ``SFT_JEPA_LAMBDA``: weight of the embedding term, >= 0 (default 1.0).
- ``SFT_JEPA_BATCH``: pairs per step (default: the SFT batch size).
- ``SFT_JEPA_K``, ``SFT_JEPA_DROPOUT``: only 0 is accepted; anything else is refused as not in MVP.
"""
from __future__ import annotations

import math
import time
from typing import Any

import torch
import torch.nn.functional as F

from nanopipe.core import UsageError, controlled, profile_values, report_error, stage_dir
from nanopipe.jepa.pairs import FILENAME, build_pairs
from nanopipe.rm.model import lm_head_hidden_states as hidden_states
from nanopipe.stages.sft import _read_jsonl, _sync, _train

NOT_IN_MVP = ("SFT_JEPA_K", "SFT_JEPA_DROPOUT")


def settings(values: dict[str, str]) -> tuple[float, int | None]:
    """(lambda, pairs per step or None for the SFT batch size); raises UsageError on a refused key."""
    for key in NOT_IN_MVP:
        raw = values.get(key, "").strip()
        if not raw:
            continue
        try:
            zero = float(raw) == 0
        except ValueError:
            zero = False
        if not zero:
            raise UsageError(f"{key}={raw} is not in MVP: the sft jepa implementation supports only {key}=0")
    raw = values.get("SFT_JEPA_LAMBDA", "1.0")
    try:
        weight = float(raw)
    except ValueError:
        weight = -1.0
    if not math.isfinite(weight) or weight < 0:
        raise UsageError(f"SFT_JEPA_LAMBDA must be a number >= 0: {raw}")
    raw = values.get("SFT_JEPA_BATCH", "")
    if not raw:
        return weight, None
    if not raw.isdigit() or int(raw) < 1:
        raise UsageError(f"SFT_JEPA_BATCH must be a positive integer: {raw}")
    return weight, int(raw)


def encode_views(tokenizer: Any, texts: list[str], sequence_len: int, device: Any) -> tuple[torch.Tensor, torch.Tensor]:
    """Right-padded BOS-prefixed ids and each row's last real position."""
    bos = tokenizer.get_bos_token_id()
    encoded = [tokenizer.encode(text, prepend=bos)[:sequence_len] for text in texts]
    width = max(2, max(len(ids) for ids in encoded))  # nanochat's training forward asserts T > 1
    ids = torch.full((len(encoded), width), bos, dtype=torch.long, device=device)
    for row, tokens in enumerate(encoded):
        ids[row, : len(tokens)] = torch.tensor(tokens, dtype=torch.long, device=device)
    last = torch.tensor([len(tokens) - 1 for tokens in encoded], dtype=torch.long, device=device)
    return ids, last


def embed(model: Any, ids: torch.Tensor, last: torch.Tensor) -> torch.Tensor:
    """Enc: the final hidden state at each row's last real token."""
    hidden = hidden_states(model, ids)
    return hidden[torch.arange(hidden.size(0), device=hidden.device), last]


def jepa_loss(model: Any, text: tuple[torch.Tensor, torch.Tensor], code: tuple[torch.Tensor, torch.Tensor]) -> torch.Tensor:
    """mean(1 - cosine(Enc(text), Enc(code))), k = 0 (identity predictor)."""
    return (1 - F.cosine_similarity(embed(model, *text).float(), embed(model, *code).float(), dim=-1)).mean()


class JepaExtension:
    """The `TrainingExtension` that adds the embedding term to the default SFT step."""

    def __init__(self, profile: str, weight: float, pair_batch: int | None):
        self.profile = profile
        self.weight = weight
        self.pair_batch = pair_batch
        self.counts: dict[str, Any] = {}
        self.losses: list[float] = []
        self.seconds: list[float] = []

    def begin(self, model: Any, tokenizer: Any, sequence_len: int, batch_size: int, device: Any) -> None:
        path = stage_dir("sft", self.profile) / FILENAME
        self.counts = build_pairs(self.profile, path)
        pairs = _read_jsonl(path)
        self.model, self.device = model, device
        self.size = min(self.pair_batch or batch_size, len(pairs))
        self.text = encode_views(tokenizer, [p["text"] for p in pairs], sequence_len, device)
        self.code = encode_views(tokenizer, [p["code"] for p in pairs], sequence_len, device)
        self.count = len(pairs)

    def _rows(self, view: tuple[torch.Tensor, torch.Tensor], index: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        ids, last = view[0][index], view[1][index]
        width = max(2, int(last.max()) + 1)
        return ids[:, :width].contiguous(), last

    def after_backward(self, step: int) -> None:
        start = step * self.size
        index = torch.tensor([(start + offset) % self.count for offset in range(self.size)], device=self.device)
        started = time.perf_counter()
        loss = jepa_loss(self.model, self._rows(self.text, index), self._rows(self.code, index))
        (self.weight * loss).backward()
        _sync(self.device)
        self.seconds.append(time.perf_counter() - started)
        self.losses.append(float(loss.detach()))

    def finish(self, metrics: dict[str, Any], losses: list[float], ce_seconds: list[float]) -> None:
        metrics.update(self.counts)
        metrics.update({
            "sft_impl": "jepa",
            "jepa_lambda": self.weight,
            "jepa_k": 0,
            "jepa_batch": self.size,
            "jepa_loss_initial": self.losses[0],
            "jepa_loss_final": self.losses[-1],
            "ce_loss_initial": losses[0],
            "ce_loss_final": losses[-1],
            "ce_wall_s_per_step": sum(ce_seconds) / len(ce_seconds),
            "jepa_wall_s_per_step": sum(self.seconds) / len(self.seconds),
        })


@controlled
def run_sft_jepa(profile: str, seed: int | None = None) -> int:
    try:
        values = profile_values(profile)
        weight, pair_batch = settings(values)
        _train(profile, int(values["SEED"]) if seed is None else int(seed), JepaExtension(profile, weight, pair_batch))
        return 0
    except (UsageError, AssertionError, ValueError, RuntimeError, FileNotFoundError, ImportError, OSError) as exc:
        report_error(exc)
        return 2
