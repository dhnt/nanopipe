"""Side stage 06b-decide: a calibrated typed-decision head on a checkpoint.

In order:

1. builds `decisions.jsonl` in the stage directory (nanopipe.decide.data.build_decisions) and merges its
   counts into metrics.json;
2. loads the backbone through nanopipe.hf.load_backbone: the stage input, which is the profile's SFT run
   by default, any completed checkpoint run given as INIT_FROM, or a pinned permissive Hugging Face model
   given as INIT_FROM=hf:<org>/<name>@<sha>;
3. holds out a seeded calibration slice of the split=train rows (DECIDE_CALIB_FRAC) and trains the
   cosine head (DECIDE_IMPL=cosine, the only implementation in MVP), with the backbone unless
   DECIDE_FREEZE_BACKBONE=1, by soft cross-entropy with AdamW;
4. fits one temperature per (type, option count) on the calibration slice by minimizing NLL;
5. scores the calibration slice (in domain) and the split=heldout workloads (held out), overall and per
   workload: accuracy, Brier, ECE (15 bins), NLL, decision flips under reversed options for choice rows,
   and mean latency per decision (batch 1, after a warm-up);
6. writes the decider (`decider/`: head, temperatures, backbone, card.json) for
   nanopipe.decide.model.load_decider. No later stage reads it.
"""
from __future__ import annotations

import json
import random
import shutil
import time
from pathlib import Path

from ..core import UsageError, act, progress, stage_dir
from ..decide import metrics as m
from ..decide.data import build_decisions
from ..decide.model import (Decider, check_impl, choices, label_index, reversed_row, temperature_key)

DEFAULTS = {
    "DECIDE_IMPL": "cosine",
    "DECIDE_STEPS": "200",
    "DECIDE_LR": "0.0001",
    "DECIDE_BATCH": "16",
    "DECIDE_MAX_LEN": "512",
    "DECIDE_FREEZE_BACKBONE": "0",
    "DECIDE_CALIB_FRAC": "0.2",
}


def settings(values: dict[str, str]) -> dict[str, str]:
    """Profile values with the stage defaults filled in, so a profile may omit any DECIDE_ key."""
    return {key: values.get(key) or default for key, default in DEFAULTS.items()}


def split_calibration(rows: list[dict], fraction: float, seed: int) -> tuple[list[dict], list[dict]]:
    """(fit rows, calibration rows): a seeded per-row slice of the train rows, both sides non-empty."""
    if not 0.0 < fraction < 1.0:
        raise UsageError(f"decide: DECIDE_CALIB_FRAC must be between 0 and 1: {fraction}")
    if len(rows) < 2:
        raise UsageError(f"decide: {len(rows)} train rows is too few to train and calibrate")
    order = list(range(len(rows)))
    random.Random(f"{seed}:decide-calib").shuffle(order)
    size = min(len(rows) - 1, max(1, round(fraction * len(rows))))
    calib = set(order[:size])
    return [r for i, r in enumerate(rows) if i not in calib], [r for i, r in enumerate(rows) if i in calib]


def soft_cross_entropy(logits, target):
    import torch
    return -(target * torch.log_softmax(logits, dim=-1)).sum()


def train(decider: Decider, rows: list[dict], options: dict[str, str], seed: int, log: list[str]) -> dict:
    """Soft cross-entropy (one-hot targets) with AdamW over shuffled rows."""
    import torch

    steps = int(options["DECIDE_STEPS"])
    if steps < 1:
        raise UsageError(f"decide: DECIDE_STEPS must be at least 1: {steps}")
    batch_size = max(1, min(int(options["DECIDE_BATCH"]), len(rows)))
    freeze = options["DECIDE_FREEZE_BACKBONE"] not in ("0", "", "false", "no")
    for parameter in decider.backbone.module.parameters():
        parameter.requires_grad_(not freeze)
    trainable = [p for p in decider.parameters(backbone=not freeze) if p.requires_grad]
    optimizer = torch.optim.AdamW(trainable, lr=float(options["DECIDE_LR"]), weight_decay=0.0)
    decider.train()
    if freeze:
        decider.backbone.module.eval()
    shuffler = random.Random(f"{seed}:decide-train")
    order: list[int] = []
    first, last = 0.0, 0.0
    for step in range(steps):
        if len(order) < batch_size:
            order = list(range(len(rows)))
            shuffler.shuffle(order)
        batch = [rows[i] for i in order[:batch_size]]
        order = order[batch_size:]
        logits = decider.logits(batch)
        losses = []
        for row, row_logits in zip(batch, logits):
            target = torch.zeros_like(row_logits)
            target[label_index(row)] = 1.0
            losses.append(soft_cross_entropy(row_logits, target))
        loss = torch.stack(losses).mean()
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(trainable, 1.0)
        optimizer.step()
        last = float(loss.detach())
        if step == 0:
            first = last
        control = progress(step + 1, steps, last)
        act(control)  # no resume point: pause ends as stopped
        if step % max(1, steps // 5) == 0 or step == steps - 1:
            log.append(f"step {step + 1}/{steps} loss {last:.4f}")
    for parameter in decider.backbone.module.parameters():
        parameter.requires_grad_(False)
    decider.eval()
    return {"steps": steps, "batch": batch_size, "first_loss": first, "final_loss": last,
            "backbone_frozen": 1 if freeze else 0, "trained_params": sum(p.numel() for p in trainable)}


def raw_logits(decider: Decider, rows: list[dict], chunk: int = 16) -> list[list[float]]:
    import torch

    out = []
    with torch.no_grad():
        for start in range(0, len(rows), chunk):
            out.extend(row.tolist() for row in decider.logits(rows[start:start + chunk]))
    return out


def calibrate(decider: Decider, rows: list[dict]) -> dict:
    """One temperature per (type, option count), fit on `rows`; returns NLL before and after."""
    logits = raw_logits(decider, rows)
    labels = [label_index(row) for row in rows]
    groups: dict[str, list[int]] = {}
    for i, row in enumerate(rows):
        groups.setdefault(temperature_key(row), []).append(i)
    decider.temperatures = {key: m.fit_temperature([logits[i] for i in idx], [labels[i] for i in idx])
                            for key, idx in sorted(groups.items())}
    before = m.nll([m.softmax(row) for row in logits], labels)
    after = m.nll([m.softmax(row, decider.temperatures[temperature_key(r)]) for row, r in zip(logits, rows)], labels)
    return {"nll_uncalibrated": before, "nll": after, "temperatures": dict(decider.temperatures)}


def score_rows(decider: Decider, rows: list[dict]) -> dict:
    """Overall and per-workload scores for one row set; answers are timed one at a time (batch 1)."""
    if not rows:
        return {"overall": {"rows": 0}, "by_workload": {}}
    decider.answer(rows[0])  # warm-up, not timed
    records = []
    for row in rows:
        started = time.perf_counter()
        answer = decider.answer(row)
        elapsed = (time.perf_counter() - started) * 1000.0
        record = {"workload": row["workload"], "type": row["type"], "probabilities": answer["probabilities"],
                  "label": label_index(row), "latency_ms": elapsed, "flip": None}
        if row["type"] == "choice":
            flipped = decider.answer(reversed_row(row))["probabilities"]
            original = m.argmax(answer["probabilities"])
            record["flip"] = int(original != len(choices(row)) - 1 - m.argmax(flipped))
        records.append(record)

    def summarize(items: list[dict]) -> dict:
        out = m.summary([r["probabilities"] for r in items], [r["label"] for r in items])
        checked = [r["flip"] for r in items if r["flip"] is not None]
        out.update({"flips": sum(checked), "flip_rows": len(checked),
                    "latency_ms": sum(r["latency_ms"] for r in items) / len(items)})
        return out

    workloads = sorted({r["workload"] for r in records})
    return {"overall": summarize(records),
            "by_workload": {w: summarize([r for r in records if r["workload"] == w]) for w in workloads}}


def _max_len(backbone, requested: int) -> int:
    from ..hf import HfBackbone
    if isinstance(backbone, HfBackbone):
        limit = getattr(backbone.module.config, "max_position_embeddings", None) or requested
    else:
        limit = int(backbone.module.config.sequence_len)
    return min(requested, int(limit))


def _source_record(input_path, directory: Path) -> dict:
    from ..hf import PROVENANCE, is_hf
    source = str(input_path)
    if is_hf(source):
        record = json.loads((directory / PROVENANCE).read_text(encoding="utf-8"))
        return {"kind": "hf", "source": source, "repo": record["repo"], "revision": record["revision"],
                "licence": record["licence"]}
    return {"kind": "nanochat", "source": source, "revision": None, "licence": None}


def _nanochat_meta(input_path) -> dict:
    from nanochat.checkpoint_manager import find_last_step
    path = Path(input_path) / "ckpt"
    return json.loads((path / f"meta_{find_last_step(str(path)):06d}.json").read_text(encoding="utf-8"))


def run_stage(profile: str, seed: int, device: str, input_path, values: dict[str, str], metrics: dict) -> None:
    """The handler nanopipe.core.run_stage calls for stage decide."""
    import torch
    from ..hf import is_hf, load_backbone

    options = settings(values)
    impl = check_impl(options["DECIDE_IMPL"])
    directory = stage_dir("decide", profile)
    log = [f"decide: profile {profile} seed {seed} device {device} impl {impl} input {input_path}"]

    counts = build_decisions(profile, directory)
    rows = [json.loads(line) for line in (directory / "decisions.jsonl").read_text(encoding="utf-8").splitlines() if line]
    fit_rows, calib_rows = split_calibration([r for r in rows if r["split"] == "train"],
                                             float(options["DECIDE_CALIB_FRAC"]), seed)
    heldout_rows = [r for r in rows if r["split"] == "heldout"]
    log.append(f"rows: {len(fit_rows)} train / {len(calib_rows)} calibration / {len(heldout_rows)} held out")

    torch.manual_seed(seed)
    backbone = load_backbone(str(input_path) if is_hf(str(input_path)) else Path(input_path), profile, device,
                             record_dir=directory)
    max_len = _max_len(backbone, int(options["DECIDE_MAX_LEN"]))
    source = _source_record(input_path, directory)
    decider = Decider(backbone, max_len, card={
        "profile": profile, "seed": seed, "backbone": source,
        "keys": {key: options[key] for key in DEFAULTS}})
    training = train(decider, fit_rows, options, seed, log)
    calibration = calibrate(decider, calib_rows)
    log.append("temperatures: " + ", ".join(f"{k} {v:.3f}" for k, v in calibration["temperatures"].items()))
    calib_scores = score_rows(decider, calib_rows)
    heldout_scores = score_rows(decider, heldout_rows)

    meta = None if source["kind"] == "hf" else _nanochat_meta(input_path)
    shutil.rmtree(directory / "decider", ignore_errors=True)  # no stale backbone of the other format
    decider.save(directory / "decider", meta)

    metrics.update(counts)
    metrics.update({
        "impl": impl, "backbone": source, "max_len": max_len,
        "rows_fit": len(fit_rows), "rows_calib": len(calib_rows),
        "training": training,
        "calibration": calibration,
        "calib": calib_scores,
        "heldout": heldout_scores,
    })
    for name, scores in (("calib", calib_scores), ("heldout", heldout_scores)):
        overall = scores["overall"]
        log.append(f"{name}: " + ", ".join(f"{k} {overall[k]:.3f}" for k in ("accuracy", "brier", "ece") if k in overall))
    log.append(f"decider -> {directory / 'decider'}")
    (directory / "log.txt").write_text("\n".join(log) + "\n", encoding="utf-8")


__all__ = ["run_stage", "settings", "split_calibration", "calibrate", "score_rows", "train"]
