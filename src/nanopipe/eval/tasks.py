"""Domain task sets: loading, fixed train/held-out split, and the decontamination manifest."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from ..source import ROOT

DATA = ROOT / "data" / "eval"
SETS = ("bash", "bashsharp", "todo")
SPLITS = ("train", "heldout")


def normalize(text: str) -> str:
    """Canonical form used for hashing and for decontamination matching."""
    return re.sub(r"\s+", " ", text.strip().lower())


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def load_set(name: str, split: str | None = None, directory: Path = DATA) -> list[dict]:
    rows = [json.loads(line) for line in (directory / f"{name}.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    for row in rows:
        if row["split"] not in SPLITS:
            raise ValueError(f"{name}/{row['id']}: bad split {row['split']!r}")
    return [r for r in rows if split is None or r["split"] == split]


def build_manifest(directory: Path = DATA) -> dict:
    sets = {}
    for name in SETS:
        raw = (directory / f"{name}.jsonl").read_bytes()
        tasks = [{"id": r["id"], "split": r["split"], "prompt_sha256": sha256_text(normalize(r["prompt"])),
                  "solution_sha256": sha256_text(normalize(r["solution"]))} for r in load_set(name, directory=directory)]
        sets[name] = {"file": f"{name}.jsonl", "file_sha256": hashlib.sha256(raw).hexdigest(),
                      "counts": {s: sum(t["split"] == s for t in tasks) for s in SPLITS}, "tasks": tasks}
    heldout = sorted(t["prompt_sha256"] for s in sets.values() for t in s["tasks"] if t["split"] == "heldout")
    return {"version": 1, "normalization": "lowercase, collapse whitespace, strip",
            "heldout_prompt_sha256": heldout, "heldout_sha256": sha256_text("\n".join(heldout)), "sets": sets}


def write_manifest(directory: Path = DATA) -> Path:
    path = directory / "manifest.json"
    path.write_text(json.dumps(build_manifest(directory), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def verify_manifest(directory: Path = DATA) -> dict:
    """Return the manifest after checking it matches the task files byte for byte."""
    recorded = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if recorded != build_manifest(directory):
        raise ValueError("data/eval/manifest.json is stale; run `python -m nanopipe.eval.tasks`")
    return recorded


def heldout_hashes(directory: Path = DATA) -> set[str]:
    """For stage 01: sha256 of normalized held-out prompts. Training text containing any held-out
    prompt (after `normalize`) must be dropped."""
    return set(verify_manifest(directory)["heldout_prompt_sha256"])


if __name__ == "__main__":
    print(write_manifest())
