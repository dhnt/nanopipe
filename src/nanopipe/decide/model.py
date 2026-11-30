"""The typed-decision head (`DECIDE_IMPL=cosine`) and the decider the stage writes.

The cosine head follows the readout of Rastogi, "Small Heads, Strong Decisions" (arXiv 2611.15592,
CC BY 4.0; the idea only, no code or text is copied): the state with its question and each option (or
score level description) are encoded as separate sequences, each pooled at its last real token from the
backbone's final hidden states, projected by two small linear maps, and scored as

    logit_i = s * cosine(W_q h_q, W_o h_o_i)

with a learned scale `s`. A temperature per (type, option count), fitted after training, turns the
logits into calibrated probabilities. Options are encoded independently of each other, so the head does
not see their order.

A decider directory holds:

    card.json   impl, backbone source / revision / licence, head sizes, keys, temperatures
    head.pt     the head's weights and the temperatures
    ckpt/       the backbone, when it is one of our nanochat runs (nanochat format)
    hf/         the backbone, when it is a Hugging Face model (save_pretrained)

`load_decider(directory, device)` returns a `Decider`; `decider.answer(question)` returns
`{"type", "probabilities", "answer"}` and, for a score question, `"value"` (the probability-weighted level).
"""
from __future__ import annotations

import json
from pathlib import Path

from ..core import UsageError
from .data import TYPES, WORKLOADS, YESNO
from .metrics import softmax

IMPLS = ("cosine",)
CARD = "card.json"
HEAD = "head.pt"
SCALE_INIT = 10.0
PROJ_DIM = 256


def check_impl(impl: str) -> str:
    impl = "cosine" if impl in ("", "default") else impl
    if impl not in IMPLS:
        raise UsageError(f"decide: DECIDE_IMPL={impl} is not in MVP; the only implementation is cosine")
    return impl


def complete(question: dict) -> dict:
    """A question with its type and options filled in from the workload, if it names one."""
    question = dict(question)
    spec = WORKLOADS.get(question.get("workload", ""))
    if spec:
        question.setdefault("type", spec["type"])
        question.setdefault("question", spec["question"])
        if spec["type"] == "score":
            question.setdefault("levels", [dict(level) for level in spec["levels"]])
        else:
            question.setdefault("options", list(spec.get("options", YESNO)))
    if question.get("type") == "yesno":
        question.setdefault("options", list(YESNO))
    if question.get("type") not in TYPES:
        raise UsageError(f"decide: question type must be one of {', '.join(TYPES)}")
    if not isinstance(question.get("state"), str) or not isinstance(question.get("question"), str):
        raise UsageError("decide: a question needs text fields state and question")
    if len(choices(question)) < 2:
        raise UsageError("decide: a question needs at least two options or levels")
    return question


def question_text(row: dict) -> str:
    return f"State:\n{row['state']}\n\nQuestion: {row['question']}"


def choices(row: dict) -> list[str]:
    """The texts scored against the question: options, or the score levels' descriptions."""
    if row["type"] == "score":
        return [level["description"] for level in row.get("levels", [])]
    return [str(option) for option in row.get("options", [])]


def label_index(row: dict) -> int:
    if row["type"] == "yesno":
        return YESNO.index(row["label"])
    if row["type"] == "score":
        return [level["value"] for level in row["levels"]].index(row["label"])
    return int(row["label"])


def temperature_key(row: dict) -> str:
    return f"{row['type']}:{len(choices(row))}"


def reversed_row(row: dict) -> dict:
    """The same question with its options (or levels) in reverse order."""
    out = dict(row)
    if row["type"] == "score":
        out["levels"] = list(reversed(row["levels"]))
    else:
        out["options"] = list(reversed(row["options"]))
    return out


def _head_class():
    import torch

    class CosineHead(torch.nn.Module):
        def __init__(self, hidden: int, dim: int):
            super().__init__()
            self.q = torch.nn.Linear(hidden, dim, bias=False)
            self.o = torch.nn.Linear(hidden, dim, bias=False)
            self.log_scale = torch.nn.Parameter(torch.tensor(float(SCALE_INIT)).log())

        def forward(self, h_q, h_o):
            q = torch.nn.functional.normalize(self.q(h_q), dim=-1)
            o = torch.nn.functional.normalize(self.o(h_o), dim=-1)
            return self.log_scale.exp() * q, o

    return CosineHead


class Decider:
    """A backbone (nanopipe.hf.Backbone) plus the cosine head and its temperatures."""

    def __init__(self, backbone, max_len: int, proj_dim: int | None = None, head=None,
                 temperatures: dict | None = None, card: dict | None = None):
        import torch

        self.backbone = backbone
        self.max_len = int(max_len)
        self.proj_dim = int(proj_dim or min(PROJ_DIM, backbone.hidden_size))
        self.head = head if head is not None else _head_class()(backbone.hidden_size, self.proj_dim)
        self.head.to(backbone.device, dtype=torch.float32)
        self.temperatures = dict(temperatures or {})
        self.card = dict(card or {})

    @property
    def device(self):
        return self.backbone.device

    def parameters(self, backbone: bool = True):
        params = list(self.head.parameters())
        return params + [p for p in self.backbone.module.parameters()] if backbone else params

    def train(self):
        self.backbone.module.train()
        self.head.train()

    def eval(self):
        self.backbone.module.eval()
        self.head.eval()

    def embed(self, texts: list[str]):
        """Last-real-token pooled final hidden states, (len(texts), hidden), float32."""
        import torch
        from ..rm.model import encode_batch

        ids, mask = encode_batch([self.backbone.encode(text) for text in texts], self.max_len, self.device,
                                 pad_id=self.backbone.pad_id)
        hidden = self.backbone.hidden_states(ids, mask)
        last = mask.to(torch.long).sum(1) - 1
        return hidden[torch.arange(hidden.size(0), device=hidden.device), last].to(torch.float32)

    def logits(self, rows: list[dict]):
        """Uncalibrated logits, one 1-D tensor per row (its options in the row's order)."""
        texts = sorted({text for row in rows for text in choices(row)})
        where = {text: i for i, text in enumerate(texts)}
        q, o = self.head(self.embed([question_text(row) for row in rows]), self.embed(texts))
        return [q[i] @ o[[where[text] for text in choices(row)]].T for i, row in enumerate(rows)]

    def probabilities(self, rows: list[dict], calibrated: bool = True) -> list[list[float]]:
        import torch

        with torch.no_grad():
            logits = self.logits(rows)
        return [softmax(row_logits.tolist(), self.temperatures.get(temperature_key(row), 1.0) if calibrated else 1.0)
                for row, row_logits in zip(rows, logits)]

    def answer(self, question: dict) -> dict:
        """The typed answer: {"type", "probabilities", "answer"} plus "value" for a score question."""
        row = complete(question)
        probs = self.probabilities([row])[0]
        top = max(range(len(probs)), key=probs.__getitem__)
        if row["type"] == "score":
            values = [level["value"] for level in row["levels"]]
            return {"type": "score", "probabilities": probs, "answer": values[top],
                    "value": sum(p * v for p, v in zip(probs, values))}
        if row["type"] == "yesno":
            return {"type": "yesno", "probabilities": probs, "answer": row["options"][top]}
        return {"type": "choice", "probabilities": probs, "answer": top}

    def save(self, directory: Path, meta: dict | None = None) -> None:
        """Write head.pt, card.json and the backbone (ckpt/ for nanochat, hf/ for Hugging Face)."""
        import torch
        from ..hf import HfBackbone

        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        if isinstance(self.backbone, HfBackbone):
            self.backbone.module.save_pretrained(str(directory / "hf"))
            self.backbone.tokenizer.save_pretrained(str(directory / "hf"))
            kind = "hf"
        else:
            from nanochat.checkpoint_manager import save_checkpoint as nanochat_save
            nanochat_save(str(directory / "ckpt"), 0, self.backbone.module.state_dict(), None, meta or {})
            kind = "nanochat"
        torch.save({"head": {k: v.detach().cpu() for k, v in self.head.state_dict().items()},
                    "temperatures": dict(self.temperatures)}, directory / HEAD)
        card = dict(self.card) | {"impl": "cosine", "backbone_format": kind, "hidden_size": self.backbone.hidden_size,
                                  "proj_dim": self.proj_dim, "max_len": self.max_len,
                                  "temperatures": dict(self.temperatures),
                                  "entry_point": "nanopipe.decide.model.load_decider"}
        (directory / CARD).write_text(json.dumps(card, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load_decider(directory, device="cpu", profile: str | None = None) -> Decider:
    """A trained decider from a stage directory (or its `decider/` subdirectory)."""
    import torch
    from ..hf import HfBackbone, load_backbone

    directory = Path(directory)
    if not (directory / CARD).is_file() and (directory / "decider" / CARD).is_file():
        directory = directory / "decider"
    if not (directory / CARD).is_file():
        raise UsageError(f"decide: no decider at {directory}; run stage decide first")
    card = json.loads((directory / CARD).read_text(encoding="utf-8"))
    check_impl(card.get("impl", ""))
    if card["backbone_format"] == "hf":
        backbone = HfBackbone.from_directory(directory / "hf", device)
    else:
        backbone = load_backbone(directory, profile or card["profile"], device)
    state = torch.load(directory / HEAD, map_location=str(device), weights_only=True)
    head = _head_class()(backbone.hidden_size, int(card["proj_dim"]))
    head.load_state_dict(state["head"])
    decider = Decider(backbone, card["max_len"], card["proj_dim"], head, state["temperatures"], card)
    decider.eval()
    return decider
