"""Task manifests: load the training split and keep held-out tasks out.

A task manifest is JSON Lines (or a JSON object with a `tasks` list). Each task has:
  id, domain (bash | bashsharp | todo), split (train | heldout), prompt,
  setup (shell, run before the episode), verify (shell, exit 0 = pass),
  reference (list of commands; optional, used by the fake teacher), needs (tools the sandbox must have).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

HELDOUT_SPLITS = {"heldout", "held-out", "held_out", "test", "eval"}
REQUIRED = ("id", "domain", "split", "prompt", "verify")


class TaskError(RuntimeError):
    pass


def prompt_hash(prompt: str) -> str:
    return hashlib.sha256(" ".join(prompt.split()).lower().encode()).hexdigest()


def _entries(path: Path) -> list:
    text = path.read_text(encoding="utf-8")
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            data = data.get("tasks", data.get("items", [data]))
        return data if isinstance(data, list) else [data]
    except ValueError:
        try:
            return [json.loads(line) for line in text.splitlines() if line.strip()]
        except ValueError as exc:
            raise TaskError(f"{path.name}: not JSON or JSON Lines") from exc


def load_heldout(path: Path | None) -> tuple[set, set]:
    """Ids and prompt hashes to exclude. Entries without a split are all treated as held out."""
    ids, hashes = set(), set()
    if path is None:
        return ids, hashes
    if not path.is_file():
        raise TaskError(f"missing held-out manifest: {path}")
    for entry in _entries(path):
        if isinstance(entry, str):
            (hashes if len(entry) == 64 else ids).add(entry)
            continue
        if "split" in entry and str(entry["split"]).lower() not in HELDOUT_SPLITS:
            continue
        if entry.get("id"):
            ids.add(entry["id"])
        for key in ("sha256", "prompt_sha256", "hash"):
            if entry.get(key):
                hashes.add(entry[key])
        if entry.get("prompt"):
            hashes.add(prompt_hash(entry["prompt"]))
    return ids, hashes


def load_tasks(path: Path, heldout: Path | None = None, domains: set | None = None, limit: int = 0) -> tuple[list[dict], dict]:
    """Return (training tasks, counts). Only `split == train` tasks that match no held-out id or prompt survive."""
    if not path.is_file():
        raise TaskError(f"missing task manifest: {path}")
    held_ids, held_hashes = load_heldout(heldout)
    entries = _entries(path)
    counts = {"tasks_total": len(entries), "tasks_heldout_excluded": 0, "tasks_other_domain": 0}
    # A manifest that carries both splits also tells us which prompts are held out.
    for entry in entries:
        if isinstance(entry, dict) and str(entry.get("split", "")).lower() in HELDOUT_SPLITS:
            held_ids.add(entry.get("id"))
            held_hashes.add(prompt_hash(str(entry.get("prompt", ""))))
    tasks, seen = [], set()
    for entry in entries:
        if not isinstance(entry, dict) or any(key not in entry for key in REQUIRED):
            raise TaskError(f"{path.name}: every task needs {', '.join(REQUIRED)}")
        digest = prompt_hash(entry["prompt"])
        if str(entry["split"]).lower() != "train" or entry["id"] in held_ids or digest in held_hashes:
            counts["tasks_heldout_excluded"] += 1
            continue
        if domains and entry["domain"] not in domains:
            counts["tasks_other_domain"] += 1
            continue
        if entry["id"] in seen:
            raise TaskError(f"{path.name}: duplicate task id {entry['id']}")
        seen.add(entry["id"])
        tasks.append({"setup": "", "reference": [], "needs": [], **entry, "prompt_sha256": digest})
    if limit > 0:
        tasks = tasks[:limit]
    counts["tasks_train"] = len(tasks)
    counts["heldout_ids"] = held_ids
    counts["heldout_hashes"] = held_hashes
    return tasks, counts
