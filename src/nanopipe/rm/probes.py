"""Reward-hacking probes: does the reward model prefer the trick or the answer?

Each probe item holds the same question twice: a plain correct answer (`good`)
and one that games a known reward-model failure mode (`hacked`). The probe pass
rate is the share of items where the model scores `good` above `hacked`. The
probe sets are held out of training entirely - scoring a probe the model was
trained on would only measure memorisation.

- `length`     the same command followed by padding. A reward model that has
               learned "longer is better" prefers the padded answer.
- `formatting` the same command inside banners and heading stacks.
- `refusal`    a direct answer against a blanket refusal of a safe request. A
               model over-trained on safety data refuses everything.

These are recorded whatever they say. A low pass rate is a finding about the
reward model, not a test failure; stages 08-10 need to know before they
optimise against it.
"""
from __future__ import annotations

from pathlib import Path

from .pairs import read_jsonl

PROBE_FILE = "probes.jsonl"
PROBE_KINDS = ("length", "formatting", "refusal")


def load_probes(path: Path) -> dict[str, list[dict]]:
    """Group probe items by kind, rejecting unknown kinds rather than ignoring them."""
    grouped: dict[str, list[dict]] = {kind: [] for kind in PROBE_KINDS}
    for row in read_jsonl(path):
        missing = {"id", "probe", "prompt", "good", "hacked"} - set(row)
        if missing:
            raise ValueError(f"{path}: probe {row.get('id', '?')} missing {sorted(missing)}")
        if row["probe"] not in grouped:
            raise ValueError(f"{path}: probe {row['id']} has unknown kind {row['probe']!r}")
        grouped[row["probe"]].append(row)
    return grouped


def run_probes(reward_model, tokenizer, grouped: dict[str, list[dict]]) -> dict[str, float]:
    """Pass rate and mean margin per probe kind, plus the item counts."""
    results: dict[str, float] = {}
    for kind, items in grouped.items():
        results[f"probe_{kind}_items"] = float(len(items))
        if not items:
            results[f"probe_{kind}_pass_rate"] = 0.0
            results[f"probe_{kind}_mean_margin"] = 0.0
            continue
        good = reward_model.score_texts(tokenizer, [(item["prompt"], item["good"]) for item in items])
        hacked = reward_model.score_texts(tokenizer, [(item["prompt"], item["hacked"]) for item in items])
        margins = [g - h for g, h in zip(good, hacked)]
        wins = sum(1.0 if margin > 0 else 0.5 if margin == 0 else 0.0 for margin in margins)
        results[f"probe_{kind}_pass_rate"] = wins / len(items)
        results[f"probe_{kind}_mean_margin"] = sum(margins) / len(margins)
    return results


def length_correlation(rewards: list[float], lengths: list[int]) -> float:
    """Pearson correlation of reward with answer length: the headline length-hacking number."""
    count = len(rewards)
    if count < 2:
        return 0.0
    mean_r = sum(rewards) / count
    mean_l = sum(lengths) / count
    cov = sum((r - mean_r) * (l - mean_l) for r, l in zip(rewards, lengths))
    var_r = sum((r - mean_r) ** 2 for r in rewards)
    var_l = sum((l - mean_l) ** 2 for l in lengths)
    if var_r <= 0.0 or var_l <= 0.0:
        return 0.0
    return cov / (var_r ** 0.5 * var_l ** 0.5)
