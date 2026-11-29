"""Where stage 07's preference pairs come from, and how they are split.

Two sources, both reaching the stage as JSONL:

verifier  `rm_pairs.jsonl` - already ranked, `chosen` beats `rejected` because a
          verifier ran both and one passed. Stage 06 writes this file into its
          run directory; until it does, the committed seed set in `data/rm/`
          stands in so the stage is testable on its own.
judge     `rm_candidates.jsonl` - unranked `response_a` / `response_b`, ranked at
          run time by a judge against the committed constitution (see judge.py).

The train/held-out split is by a hash of the pair id, so it is the same split
every run and on every machine, and adding pairs does not reshuffle the ones
already there.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

VERIFIER_FILE = "rm_pairs.jsonl"
CANDIDATE_FILE = "rm_candidates.jsonl"
SEED_VERIFIER = "pairs_verifier.jsonl"
SEED_CANDIDATES = "pairs_candidates.jsonl"
# Stage 06 ships its verifier-ranked pairs from a side stage beside the SFT run
# (announced by S6 on 2026-11-29), in a richer per-side shape than the flat
# `rm_pairs.jsonl` above. Both are read; this one is adapted.
TRAJECTORY_DIR = "05a-trajectories"
TRAJECTORY_FILE = "pairs.jsonl"


@dataclass(frozen=True)
class Pair:
    id: str
    source: str
    prompt: str
    chosen: str
    rejected: str

    def as_dict(self) -> dict:
        return {"id": self.id, "source": self.source, "prompt": self.prompt,
                "chosen": self.chosen, "rejected": self.rejected}


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{number}: not JSON: {exc}") from exc
    return rows


def resolve_input(stage_input: Path, seed_dir: Path, name: str, seed_name: str) -> tuple[Path, bool]:
    """Prefer what the previous stage wrote; fall back to the committed seed set."""
    produced = stage_input / name
    if produced.is_file():
        return produced, True
    seed = seed_dir / seed_name
    if not seed.is_file():
        raise FileNotFoundError(f"rm: no {name} in {stage_input} and no seed set at {seed}")
    return seed, False


def load_verifier_pairs(path: Path) -> list[Pair]:
    pairs = []
    for row in read_jsonl(path):
        missing = {"id", "prompt", "chosen", "rejected"} - set(row)
        if missing:
            raise ValueError(f"{path}: verifier pair {row.get('id', '?')} missing {sorted(missing)}")
        pairs.append(Pair(str(row["id"]), row.get("source", "verifier"),
                          row["prompt"], row["chosen"], row["rejected"]))
    return pairs


def _answer_text(side) -> str:
    """The answer out of one side of a stage-06 pair: a string, or the last assistant turn."""
    if isinstance(side, str):
        return side
    if isinstance(side, dict):
        if isinstance(side.get("messages"), list):
            replies = [message.get("content", "") for message in side["messages"]
                       if isinstance(message, dict) and message.get("role") == "assistant"]
            if replies:
                return str(replies[-1])
        for key in ("content", "text", "response", "completion"):
            if isinstance(side.get(key), str):
                return side[key]
    raise ValueError(f"cannot read an answer out of {side!r}")


def load_trajectory_pairs(path: Path) -> list[Pair]:
    """Stage 06's own pair file, flattened to (prompt, chosen, rejected).

    Rows look like `{task_id, kind, label_source, system, prompt, chosen: {messages,
    ...}, rejected: {...}}`. Only verifier-labelled rows are taken: an unlabelled
    or judge-labelled row would double-count against the judge pass below.
    """
    pairs = []
    for row in read_jsonl(path):
        missing = {"prompt", "chosen", "rejected"} - set(row)
        if missing:
            raise ValueError(f"{path}: pair {row.get('task_id', '?')} missing {sorted(missing)}")
        if row.get("label_source", "verifier") != "verifier":
            continue
        prompt = row["prompt"]
        if row.get("system"):
            prompt = f"{row['system']}\n{prompt}"
        identifier = str(row.get("id") or row.get("task_id") or len(pairs))
        kind = row.get("kind")
        pairs.append(Pair(f"{identifier}:{kind}" if kind else identifier, "verifier",
                          prompt, _answer_text(row["chosen"]), _answer_text(row["rejected"])))
    return pairs


def rank_candidates(path: Path, constitution: str, judge) -> tuple[list[Pair], int]:
    """Apply the judge to every candidate. Returns the ranked pairs and the ties dropped."""
    pairs, ties = [], 0
    for row in read_jsonl(path):
        missing = {"id", "prompt", "response_a", "response_b"} - set(row)
        if missing:
            raise ValueError(f"{path}: candidate {row.get('id', '?')} missing {sorted(missing)}")
        verdict = judge(constitution, row["prompt"], row["response_a"], row["response_b"])
        if verdict not in ("a", "b", "tie"):
            raise ValueError(f"judge returned {verdict!r} for {row['id']}; expected a, b or tie")
        if verdict == "tie":
            ties += 1
            continue
        chosen, rejected = ("response_a", "response_b") if verdict == "a" else ("response_b", "response_a")
        pairs.append(Pair(str(row["id"]), row.get("source", "judge"),
                          row["prompt"], row[chosen], row[rejected]))
    return pairs, ties


def split(pairs: list[Pair], heldout_fraction: float, salt: str = "nanopipe-rm") -> tuple[list[Pair], list[Pair]]:
    """Deterministic per-id split. Same ids in, same split out, on any machine."""
    if not 0.0 < heldout_fraction < 1.0:
        raise ValueError(f"RM_HELDOUT_FRAC must be between 0 and 1: {heldout_fraction}")
    train, heldout = [], []
    threshold = heldout_fraction * 2 ** 32
    buckets = {}
    for pair in pairs:
        digest = hashlib.sha256(f"{salt}:{pair.id}".encode()).digest()
        bucket = int.from_bytes(digest[:4], "big")
        buckets[pair.id] = bucket
        (heldout if bucket < threshold else train).append(pair)
    # With few pairs the hash split can leave one side empty. Move the pair whose bucket is
    # closest to the threshold, so the split stays deterministic and both sides exist.
    if len(pairs) >= 2 and not heldout:
        moved = min(train, key=lambda p: buckets[p.id])
        train.remove(moved); heldout.append(moved)
    elif len(pairs) >= 2 and not train:
        moved = max(heldout, key=lambda p: buckets[p.id])
        heldout.remove(moved); train.append(moved)
    return train, heldout


def dedupe(pairs: list[Pair]) -> list[Pair]:
    """Keep the first pair for each id; a later source does not silently shadow an earlier one."""
    seen, out = set(), []
    for pair in pairs:
        if pair.id in seen:
            continue
        seen.add(pair.id)
        out.append(pair)
    return out


def write_jsonl(path: Path, pairs: list[Pair]) -> None:
    path.write_text("".join(json.dumps(pair.as_dict()) + "\n" for pair in pairs), encoding="utf-8")
