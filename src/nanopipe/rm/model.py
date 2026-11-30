"""A scalar reward head on a nanochat GPT backbone.

The head reads the backbone's final hidden state - the tensor the backbone
feeds to `lm_head` - and projects it to one number per sequence. nanochat's
`GPT.forward` returns logits or a loss and never the hidden state, so rather
than copying its trunk here we take the hidden state off `lm_head` with a
forward pre-hook. The hook also hands `lm_head` a one-position slice, because
the vocabulary projection is the most expensive part of the forward pass and
the reward model throws the logits away.
"""
from __future__ import annotations

from dataclasses import dataclass

POOLINGS = ("last", "mean")


@dataclass(frozen=True)
class RewardHeadSpec:
    """Everything needed to rebuild a reward head on top of a saved backbone."""
    n_embd: int
    pool: str = "last"
    max_len: int = 1024


def encode_pair_text(tokenizer, prompt: str, response: str) -> list[int]:
    """One sequence per candidate answer. The reward is a score for the whole thing."""
    return tokenizer.encode(f"{prompt}\n{response}")


def encode_batch(texts: list[list[int]], max_len: int, device, pad_id: int = 0):
    """Right-padded (ids, mask). Sequences keep their tail: the end of the answer.

    Causal attention means right padding cannot reach a real position, and the
    mask keeps the padding out of the pooled hidden state. nanochat's forward
    pass asserts T > 1, so a single-token sequence is padded to two.
    """
    import torch

    clipped = [ids[-max_len:] if len(ids) > max_len else ids for ids in texts]
    width = max(2, max(len(ids) for ids in clipped))
    out = torch.full((len(clipped), width), pad_id, dtype=torch.long, device=device)
    mask = torch.zeros((len(clipped), width), dtype=torch.bool, device=device)
    for row, ids in enumerate(clipped):
        keep = max(1, len(ids))
        out[row, : len(ids)] = torch.tensor(ids, dtype=torch.long, device=device)
        mask[row, :keep] = True
    return out, mask


def lm_head_hidden_states(backbone, ids):
    """A nanochat GPT's pre-`lm_head` hidden state for `ids`, shape (B, T, n_embd).

    The forward pre-hook captures the tensor `lm_head` is about to project and
    hands `lm_head` a one-position slice, so the logits we discard stay cheap.
    """
    captured = []

    def pre_hook(_module, args):
        captured.append(args[0])
        return (args[0][:, :1, :],)

    handle = backbone.lm_head.register_forward_pre_hook(pre_hook)
    try:
        backbone(ids)
    finally:
        handle.remove()
    if not captured:
        raise RuntimeError("backbone did not call lm_head; cannot read a hidden state")
    return captured[0]


class RewardModel:
    """A backbone plus a linear score head. Not an nn.Module: the backbone and the
    head are saved separately so `ckpt/` stays a plain nanochat checkpoint."""

    def __init__(self, backbone, spec: RewardHeadSpec, score=None):
        import torch

        if spec.pool not in POOLINGS:
            raise ValueError(f"pool must be one of {POOLINGS}: {spec.pool}")
        self.backbone = backbone
        self.spec = spec
        device = backbone.get_device()
        self.score = score if score is not None else torch.nn.Linear(spec.n_embd, 1, bias=False)
        if score is None:
            with torch.no_grad():
                torch.nn.init.normal_(self.score.weight, mean=0.0, std=spec.n_embd ** -0.5)
        self.score.to(device)

    @property
    def device(self):
        return self.backbone.get_device()

    def parameters(self):
        return list(self.backbone.parameters()) + list(self.score.parameters())

    def train(self):
        self.backbone.train()
        self.score.train()

    def eval(self):
        self.backbone.eval()
        self.score.eval()

    def hidden_states(self, ids):
        """The backbone's pre-`lm_head` hidden state, shape (B, T, n_embd)."""
        return lm_head_hidden_states(self.backbone, ids)

    def rewards(self, ids, mask):
        """One scalar per row of `ids`."""
        import torch

        hidden = self.hidden_states(ids)
        if self.spec.pool == "mean":
            weights = mask.to(hidden.dtype).unsqueeze(-1)
            pooled = (hidden * weights).sum(1) / weights.sum(1).clamp(min=1.0)
        else:
            last = mask.to(torch.long).sum(1) - 1
            pooled = hidden[torch.arange(hidden.size(0), device=hidden.device), last]
        return self.score(pooled.to(self.score.weight.dtype)).squeeze(-1)

    def score_texts(self, tokenizer, texts: list[tuple[str, str]]) -> list[float]:
        """The entry point stages 08-10 use: (prompt, response) pairs in, rewards out."""
        import torch

        if not texts:
            return []
        encoded = [encode_pair_text(tokenizer, prompt, response) for prompt, response in texts]
        ids, mask = encode_batch(encoded, self.spec.max_len, self.device)
        was_training = self.backbone.training
        self.eval()
        try:
            with torch.no_grad():
                values = self.rewards(ids, mask).tolist()
        finally:
            if was_training:
                self.train()
        return values

    def head_state(self) -> dict:
        return {"spec": {"n_embd": self.spec.n_embd, "pool": self.spec.pool, "max_len": self.spec.max_len},
                "score": {key: value.detach().cpu() for key, value in self.score.state_dict().items()}}

    @classmethod
    def from_head_state(cls, backbone, state: dict) -> "RewardModel":
        import torch

        spec = RewardHeadSpec(**state["spec"])
        score = torch.nn.Linear(spec.n_embd, 1, bias=False)
        score.load_state_dict(state["score"])
        return cls(backbone, spec, score=score)
