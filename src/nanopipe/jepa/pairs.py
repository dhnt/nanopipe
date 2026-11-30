"""Paired views (text, code) for the stage-06 `jepa` implementation (Sprint 758, story J1).

LLM-JEPA trains on two views of the same thing. A pair here is ``text`` (a natural-language request or
question) and ``code`` (what answers it). ``build_pairs`` is called at the start of the jepa SFT run and
writes one JSON object per line, ``{"text", "code", "source"}``, to ``jepa_pairs.jsonl``.

The file name is deliberately not ``pairs.jsonl``: stage 05a-trajectories already writes a
``pairs.jsonl`` of verifier-ranked preference pairs (chosen vs rejected episodes) for stages 07/08. The two
are different data and must not be confused.

Sources (both cleared in THIRD_PARTY.md section 6):

- ``trajectories``: the stage 05a output ``sft.jsonl``, selected exactly as stage 06 selects it
  (``nanopipe.stages.sft._load_training_rows``: only passing episodes; the tiny profile falls back to
  ``data/sft/tiny_trajectories.jsonl`` when the stage chain is not running). text = the task request (the
  first user turn); code = the commands the episode ran, in order, one per line (```bash blocks of the
  assistant turns, or the ``command`` argument of a tool call). A passing episode with no command is
  dropped and counted.
- ``gsm8k``: GSM8K train at the pinned revision, read with ``nanopipe.data.sources.hub_rows`` (the same
  loader stage 01 uses, which checks the pin and the MIT licence tag). text = question; code = the worked
  answer as published (calculator annotations and the ``#### n`` line kept). The tiny profile reads the
  GSM8K rows of the committed ``data/sft/tiny_jepa_pairs.jsonl`` instead, so it never needs the network.

Decontamination reuses stage 01's word n-gram check (``nanopipe.stages.data.heldout``: the stage-00 domain
held-out prompts and solutions, verified against ``data/eval/manifest.json``, plus the eval run's
``decontamination.json`` texts if present), with the window ``DATA_DECONTAM_N`` (default 13). To it are
added the other eval sets that could overlap these pairs: the GSM8K test split stage 09 scores (the tiny
profile: the offline samples in ``nanopipe/eval/samples.json``), stage 06's own domain eval cases
(``SFT_DOMAIN_EVAL``; tiny: ``data/sft/tiny_domain_eval.jsonl``) and the release refusal set. A pair is
dropped when ``text + "\\n" + code`` contains any reference window. Not added: the general multiple-choice
and Python benchmarks (MMLU, ARC, HumanEval, MBPP), which share no item with shell tasks or grade-school
word problems, and the reward-model probes, which evaluate the reward model rather than the policy.

Profile keys (all optional; defaults here; the ``SFT_`` prefix makes them overridable from the
environment like every stage key):

- ``SFT_JEPA_PAIRS_SOURCES``: comma list of ``trajectories``, ``gsm8k`` (default both).
- ``SFT_JEPA_PAIRS_GSM8K_MAX``: at most this many GSM8K pairs after decontamination, in the pinned file's
  order; 0 = no cap (default 0).
- ``DATA_DECONTAM_N``: the n-gram window, shared with stage 01 (13 to 20, default 13).

Exact duplicates (same normalized text and code) are kept once. The kept rows are sorted, then shuffled
with the seed (the profile ``SEED`` unless given), so the file is a function of the kept set and the seed.
"""
from __future__ import annotations

import hashlib
import json
import random
from itertools import islice
from pathlib import Path
from typing import Any, Iterable, Iterator

from nanopipe.core import UsageError, profile_values
from nanopipe.source import ROOT

FILENAME = "jepa_pairs.jsonl"
TINY_PAIRS = ROOT / "data/sft/tiny_jepa_pairs.jsonl"
SOURCES = ("trajectories", "gsm8k")
GSM8K_TRAIN = "main/train-00000-of-00001.parquet"
DEFAULTS = {"SFT_JEPA_PAIRS_SOURCES": ",".join(SOURCES), "SFT_JEPA_PAIRS_GSM8K_MAX": "0", "DATA_DECONTAM_N": "13"}


def _settings(values: dict[str, str]) -> tuple[list[str], int, int]:
    raw = values.get("SFT_JEPA_PAIRS_SOURCES", DEFAULTS["SFT_JEPA_PAIRS_SOURCES"])
    sources = [s.strip() for s in raw.split(",") if s.strip()]
    if not sources or any(s not in SOURCES for s in sources) or len(set(sources)) != len(sources):
        raise UsageError(f"SFT_JEPA_PAIRS_SOURCES must be a comma list of {', '.join(SOURCES)}")
    cap = values.get("SFT_JEPA_PAIRS_GSM8K_MAX", DEFAULTS["SFT_JEPA_PAIRS_GSM8K_MAX"])
    if not cap.isdigit():
        raise UsageError("SFT_JEPA_PAIRS_GSM8K_MAX must be a non-negative integer (0 = no cap)")
    n = values.get("DATA_DECONTAM_N", DEFAULTS["DATA_DECONTAM_N"])
    if not n.isdigit() or not 13 <= int(n) <= 20:
        raise UsageError("DATA_DECONTAM_N must be between 13 and 20")
    return sources, int(cap), int(n)


# --- trajectories -------------------------------------------------------------------------------

def _commands(message: dict[str, Any]) -> list[str]:
    """Commands an assistant turn ran: a ```bash block, or tool calls (nanochat `python` parts)."""
    from nanopipe.trajectories.generate import extract_command

    content = message["content"]
    parts = content if isinstance(content, list) else [{"type": "text", "text": content}]
    found = []
    for part in parts:
        if part.get("type") == "text":
            command = extract_command(str(part.get("text", "")))
        elif part.get("type") == "python":
            try:
                call = json.loads(part["text"])
            except (json.JSONDecodeError, KeyError, TypeError):
                continue
            arguments = call.get("arguments") if isinstance(call, dict) else None
            command = arguments.get("command") if isinstance(arguments, dict) else arguments
            command = command.strip() if isinstance(command, str) else None
        else:
            continue
        if command:
            found.append(command)
    return found


def trajectory_pair(conversation: dict[str, Any]) -> dict[str, str] | None:
    """(request, commands) of one normalized passing conversation; None when it ran no command."""
    messages = conversation["messages"]
    text = next((str(m["content"]).strip() for m in messages if m["role"] == "user"), "")
    commands = [c for m in messages if m["role"] == "assistant" for c in _commands(m)]
    if not text or not commands:
        return None
    return {"text": text, "code": "\n".join(commands), "source": "trajectories"}


def _trajectory_rows(profile: str, values: dict[str, str], counts: dict[str, Any]) -> Iterator[dict[str, str]]:
    # Stage 06's own selection: same file, same tiny fallback, passing episodes only.
    from nanopipe.stages.sft import _load_training_rows

    rows, general, passing, reason = _load_training_rows(profile, values)
    counts["jepa_pairs_trajectories_passing"] = passing
    counts["jepa_pairs_trajectories_reason"] = reason
    for conversation in rows[general:]:
        pair = trajectory_pair(conversation)
        if pair is None:
            counts["jepa_pairs_trajectories_no_code"] += 1
            continue
        yield pair


# --- GSM8K --------------------------------------------------------------------------------------

def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _gsm8k_rows(profile: str) -> Iterator[dict[str, str]]:
    if profile == "tiny":
        for row in _read_jsonl(TINY_PAIRS):
            if row.get("source") == "gsm8k":
                yield {"text": row["text"], "code": row["code"], "source": "gsm8k"}
        return
    from nanopipe.data.sources import MATH, hub_rows

    for row in hub_rows(MATH, GSM8K_TRAIN, ["question", "answer"], "mit"):
        yield {"text": row["question"], "code": row["answer"], "source": "gsm8k"}


# --- decontamination ----------------------------------------------------------------------------

def reference_texts(profile: str, values: dict[str, str]) -> list[str]:
    """Eval texts added to stage 01's held-out reference (see the module docstring)."""
    from nanopipe.eval.general import _rows as general_rows
    from nanopipe.stages.release import load_refusal_set
    from nanopipe.stages.sft import _domain_cases

    texts = [row["question"] + "\n" + row["answer"] for row in general_rows("gsm8k", profile, 0)]
    for case in _domain_cases(profile, values):
        prompt = " ".join(str(m.get("content", "")) for m in case.get("messages", []) if m.get("role") == "user")
        texts.append((prompt + "\n" + str(case.get("expected", ""))).strip())
    texts.extend(row["prompt"] for row in load_refusal_set())
    return [t for t in texts if t.strip()]


class Decontaminator:
    """Stage 01's n-gram index over the eval references; `contaminated` mirrors its row check."""

    def __init__(self, profile: str, values: dict[str, str], size: int):
        from nanopipe.data.minhash import windows
        from nanopipe.stages.data import heldout, words

        self._words, self._windows = words, windows
        self.index, self.references = heldout(profile, size)
        extra = reference_texts(profile, values)
        for text in extra:
            tokens = words(text)
            if tokens:
                width = min(size, len(tokens))
                self.index.setdefault(width, set()).update(windows(tokens, width))
        self.references["jepa_extra"] = hashlib.sha256("\n\0".join(extra).encode()).hexdigest()

    def contaminated(self, pair: dict[str, str]) -> bool:
        tokens = self._words(pair["text"] + "\n" + pair["code"])
        return any(any(g in forbidden for g in self._windows(tokens, width))
                   for width, forbidden in self.index.items())


# --- builder ------------------------------------------------------------------------------------

def _key(pair: dict[str, str]) -> str:
    from nanopipe.eval.tasks import normalize

    return normalize(pair["text"]) + "\0" + normalize(pair["code"])


def _kept(rows: Iterable[dict[str, str]], check: Decontaminator, seen: set[str], counts: dict[str, Any],
          source: str) -> Iterator[dict[str, str]]:
    for pair in rows:
        counts[f"jepa_pairs_{source}_input"] += 1
        if check.contaminated(pair):
            counts[f"jepa_pairs_{source}_contaminated"] += 1
            continue
        key = _key(pair)
        if key in seen:
            counts[f"jepa_pairs_{source}_duplicates"] += 1
            continue
        seen.add(key)
        counts[f"jepa_pairs_{source}"] += 1
        yield pair


def build_pairs(profile: str, out_path: str | Path, *, seed: int | None = None,
                values: dict[str, str] | None = None) -> dict[str, Any]:
    """Write the decontaminated pairs to ``out_path`` and return their counts.

    ``out_path`` is the file to write (by convention ``<run dir>/jepa_pairs.jsonl``, see ``FILENAME``) or an
    existing directory, which receives ``jepa_pairs.jsonl``. The returned flat dict (counts per source,
    contaminated and duplicate counts, totals, reference and output digests) is meant for the stage's
    metrics.json. Raises UsageError when no pair remains.
    """
    values = profile_values(profile) if values is None else values
    seed = int(values["SEED"]) if seed is None else int(seed)
    sources, cap, size = _settings(values)
    out = Path(out_path)
    if out.is_dir():
        out = out / FILENAME
    counts: dict[str, Any] = {f"jepa_pairs_{s}{suffix}": 0 for s in SOURCES
                              for suffix in ("", "_input", "_contaminated", "_duplicates")}
    counts.update(jepa_pairs_trajectories_passing=0, jepa_pairs_trajectories_no_code=0,
                  jepa_pairs_trajectories_reason="source not selected" if "trajectories" not in sources else "")
    check = Decontaminator(profile, values, size)
    seen: set[str] = set()
    rows: list[dict[str, str]] = []
    if "trajectories" in sources:
        rows.extend(_kept(_trajectory_rows(profile, values, counts), check, seen, counts, "trajectories"))
    if "gsm8k" in sources:
        kept = _kept(_gsm8k_rows(profile), check, seen, counts, "gsm8k")
        rows.extend(islice(kept, cap) if cap else kept)
    if not rows:
        raise UsageError("jepa pairs: no pair remains after selection and decontamination")
    # Sorted first, so the order depends only on the kept set and the seed, not on input order.
    rows.sort(key=lambda r: (r["source"], _key(r)))
    random.Random(seed).shuffle(rows)
    body = "".join(json.dumps({"text": r["text"], "code": r["code"], "source": r["source"]},
                              ensure_ascii=False, sort_keys=True) + "\n" for r in rows)
    out.parent.mkdir(parents=True, exist_ok=True)
    temp = out.with_suffix(".tmp")
    temp.write_text(body, encoding="utf-8")
    temp.replace(out)
    counts.update(
        jepa_pairs_total=len(rows),
        jepa_pairs_contaminated=sum(counts[f"jepa_pairs_{s}_contaminated"] for s in SOURCES),
        jepa_pairs_duplicates=sum(counts[f"jepa_pairs_{s}_duplicates"] for s in SOURCES),
        jepa_pairs_sources=",".join(sources),
        jepa_pairs_gsm8k_max=cap,
        jepa_pairs_decontam_n=size,
        jepa_pairs_seed=seed,
        jepa_pairs_reference_sha256=hashlib.sha256(
            json.dumps(check.references, sort_keys=True).encode()).hexdigest(),
        jepa_pairs_sha256=hashlib.sha256(body.encode()).hexdigest(),
    )
    return counts
