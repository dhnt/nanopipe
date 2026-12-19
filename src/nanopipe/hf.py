"""`INIT_FROM=hf:<org>/<name>@<revision>`: a pinned, permissively licensed Hugging Face base model.

Three steps, in this order, and the first two need no download:

1. `parse_spec` refuses anything that is not pinned to a full 40-hex commit sha
   (no network call is made for an unpinned spec);
2. `check_licence` reads the model's licence from the Hub at that revision and
   allows only a permissive allowlist; a missing licence is refused too;
3. `fetch` downloads the snapshot at exactly that revision into NANOPIPE_HOME
   and writes `init_from.json` (repo, revision, licence, time) into the stage
   directory, next to the `metrics.json` that records the stage's input.

`load_backbone` then gives a stage one small interface over either one of our
nanochat checkpoint runs or a Hugging Face model. `transformers` is imported
only on the Hugging Face path (optional extra `hf`).
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .core import UsageError, home
from .offline import require_online

PREFIX = "hf:"
PERMISSIVE = ("apache-2.0", "mit", "bsd-2-clause", "bsd-3-clause")
PROVENANCE = "init_from.json"
_SPEC = re.compile(r"hf:(?P<repo>[A-Za-z0-9][\w.-]*/[\w.-]+)@(?P<revision>[^@\s]*)")
_SHA = re.compile(r"[0-9a-f]{40}")


@dataclass(frozen=True)
class HfSpec:
    repo: str
    revision: str

    def __str__(self) -> str:
        return f"{PREFIX}{self.repo}@{self.revision}"


def is_hf(source) -> bool:
    """External Transformers backbone, including explicit offline directories."""
    return isinstance(source, str) and source.startswith((PREFIX, "local:"))


def parse_spec(spec: str) -> HfSpec:
    """`hf:<org>/<name>@<40-hex commit sha>`, or UsageError. Never touches the network."""
    match = _SPEC.fullmatch(spec or "")
    if not match or match["repo"].split("/")[1] in (".", ".."):
        raise UsageError(f"INIT_FROM {spec!r}: expected hf:<org>/<name>@<commit sha> (an unpinned model is refused)")
    if not _SHA.fullmatch(match["revision"]):
        raise UsageError(f"INIT_FROM {spec!r}: revision must be a full 40-hex commit sha, not a branch, tag or short sha")
    return HfSpec(match["repo"], match["revision"])


def _licences(info) -> list[str]:
    card = getattr(info, "card_data", None) or getattr(info, "cardData", None)
    value = None
    if card is not None:
        value = card.get("license") if hasattr(card, "get") else getattr(card, "license", None)
    if not value:
        value = [tag.split(":", 1)[1] for tag in (getattr(info, "tags", None) or []) if tag.startswith("license:")]
    if isinstance(value, str):
        value = [value]
    return [str(item).strip().lower() for item in (value or []) if str(item).strip()]


def check_licence(spec: HfSpec, api=None) -> str:
    """The model's licence at the pinned revision, if every declared licence is permissive."""
    require_online(f"Hub model licence and weights {spec}")
    if api is None:
        from huggingface_hub import HfApi
        api = HfApi()
    info = api.model_info(spec.repo, revision=spec.revision)
    sha = getattr(info, "sha", None)
    if sha and sha != spec.revision:
        raise UsageError(f"INIT_FROM {spec}: the Hub resolved the revision to {sha}")
    licences = _licences(info)
    if not licences:
        raise UsageError(f"INIT_FROM {spec}: the model declares no licence; only {', '.join(PERMISSIVE)} are accepted")
    refused = [item for item in licences if item not in PERMISSIVE]
    if refused:
        raise UsageError(f"INIT_FROM {spec}: licence {', '.join(refused)} is not permissive; only {', '.join(PERMISSIVE)} are accepted")
    return ",".join(licences)


def resolve(source: str, record_dir: Path) -> Path:
    """Resolve a licensed local snapshot before considering the Hub."""
    parsed = None
    if source.startswith("local:"):
        path = source.removeprefix("local:")
        if not path or ".." in Path(path).parts:
            raise UsageError("INIT_FROM=local: needs a directory without parent traversal")
        directory = Path(path).resolve()
    else:
        parsed = parse_spec(source)
        roots = [home() / "models"]
        if os.environ.get("NANOPIPE_MODEL_MIRROR"):
            roots.append(Path(os.environ["NANOPIPE_MODEL_MIRROR"]))
        for root in roots:
            directory = (root / parsed.repo / parsed.revision).resolve()
            if not directory.is_relative_to(root.resolve()):
                raise UsageError(f"INIT_FROM {source}: path escapes model mirror")
            if directory.exists():
                break
        else:
            require_online(f"Hub model {parsed}")
            return fetch(source, record_dir)

    record_file = directory / PROVENANCE
    if not record_file.is_file() or not record_file.resolve().is_relative_to(directory):
        raise UsageError(f"INIT_FROM {source}: missing local licence record {PROVENANCE}")
    record = json.loads(record_file.read_text(encoding="utf-8"))
    if not isinstance(record, dict) or not all(isinstance(record.get(k), str) and record[k].strip()
                                              for k in ("repo", "revision", "licence")):
        raise UsageError(f"INIT_FROM {source}: invalid local provenance")
    if parsed and (record["repo"] != parsed.repo or record["revision"] != parsed.revision
                   or record.get("source", source) != source):
        raise UsageError(f"INIT_FROM {source}: mismatched local provenance")
    if any(item.strip().lower() not in PERMISSIVE for item in record["licence"].split(",")):
        raise UsageError(f"INIT_FROM {source}: local licence is not permissive")
    record_dir.mkdir(parents=True, exist_ok=True)
    (record_dir / PROVENANCE).write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return directory


def fetch(spec: str, record_dir: Path, api=None, download=None) -> Path:
    """Refuse, or download the pinned snapshot and record its provenance. Returns the local snapshot."""
    from . import core

    parsed = parse_spec(spec)
    licence = check_licence(parsed, api=api)
    if download is None:
        from huggingface_hub import snapshot_download as download
    local = Path(download(repo_id=parsed.repo, revision=parsed.revision, cache_dir=str(core.home() / "hub")))
    record_dir = Path(record_dir)
    record_dir.mkdir(parents=True, exist_ok=True)
    record = {"source": str(parsed), "repo": parsed.repo, "revision": parsed.revision, "licence": licence,
              "url": f"https://huggingface.co/{parsed.repo}",
              "fetched": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    (record_dir / PROVENANCE).write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return local


class Backbone:
    """What a stage needs from a backbone: `encode`, `hidden_size`, `device`, `module`
    (the torch module, for parameters/train/eval) and `hidden_states(ids, mask)`,
    the last-layer hidden states as a (B, T, H) tensor."""

    hidden_size: int
    module = None
    pad_id: int = 0

    @property
    def device(self):
        return next(self.module.parameters()).device

    def encode(self, text: str) -> list[int]:
        raise NotImplementedError

    def hidden_states(self, ids, mask):
        raise NotImplementedError


class NanochatBackbone(Backbone):
    """One of our nanochat checkpoints. Causal attention with right padding, so the
    mask is not needed by the trunk; it is accepted for a uniform interface."""

    def __init__(self, model, tokenizer):
        self.module = model
        self.tokenizer = tokenizer
        self.hidden_size = model.config.n_embd

    def encode(self, text: str) -> list[int]:
        return self.tokenizer.encode(text)

    def hidden_states(self, ids, mask=None):
        from .rm.model import lm_head_hidden_states
        return lm_head_hidden_states(self.module, ids)


class HfBackbone(Backbone):
    """A Hugging Face base model (AutoModel: the trunk without the vocabulary head)."""

    def __init__(self, model, tokenizer):
        self.module = model
        self.tokenizer = tokenizer
        self.hidden_size = model.config.hidden_size
        pad = tokenizer.pad_token_id if tokenizer.pad_token_id is not None else tokenizer.eos_token_id
        self.pad_id = int(pad or 0)

    @classmethod
    def from_directory(cls, directory: Path, device="cpu") -> "HfBackbone":
        try:
            from transformers import AutoModel, AutoTokenizer
        except ImportError as exc:
            raise UsageError("External INIT_FROM needs the optional extra: uv sync --extra hf") from exc
        tokenizer = AutoTokenizer.from_pretrained(str(directory), local_files_only=True)
        model = AutoModel.from_pretrained(str(directory), local_files_only=True).to(device)
        model.eval()
        return cls(model, tokenizer)

    def encode(self, text: str) -> list[int]:
        return self.tokenizer.encode(text, add_special_tokens=False)

    def hidden_states(self, ids, mask):
        # last_hidden_state is the final layer after the closing norm: the tensor a
        # causal LM feeds its vocabulary head, as on the nanochat path.
        return self.module(input_ids=ids, attention_mask=mask.to(ids.dtype)).last_hidden_state


def load_backbone(source, profile: str, device="cpu", record_dir: Path | None = None) -> Backbone:
    """`source` is an `hf:` or `local:` spec (resolved, licence-checked and recorded in `record_dir`)
    or a completed nanochat run directory (the one holding `ckpt/`)."""
    if is_hf(source):
        if record_dir is None:
            raise UsageError("External INIT_FROM needs a stage directory to record its provenance")
        return HfBackbone.from_directory(resolve(source, record_dir), device)
    import torch
    from . import core

    core.ensure_source()
    from nanochat.checkpoint_manager import build_model, find_last_step
    core._prepare_loader(profile)
    path = Path(source) / "ckpt"
    model, tokenizer, _meta = build_model(str(path), find_last_step(str(path)), torch.device(device), "eval")
    return NanochatBackbone(model, tokenizer)
