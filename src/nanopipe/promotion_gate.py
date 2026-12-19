"""Compare masked mean assistant token losses on every held-out suite."""
from contextlib import redirect_stdout
import math
from pathlib import Path
import sys

from . import core
from .device import resolve_device
from .eval.tasks import SETS, load_set, verify_manifest


def _suites(recent):
    manifest = verify_manifest()
    suites = {}
    for name in SETS:
        cases = load_set(name, "heldout")
        if not cases or len(cases) != manifest["sets"][name]["counts"]["heldout"]:
            raise core.UsageError(f"incomplete held-out suite: {name}")
        suites[name] = [dict(messages=[dict(role="user", content=case["prompt"]),
                                       dict(role="assistant", content=case["solution"])])
                        for case in cases]
    if not recent or any(row.get("split") != "heldout" for row in recent):
        raise core.UsageError("promotion requires a nonempty held-out recent slice")
    return {**suites, "recent": recent}


def _windows(ids, mask, length):
    """Score every assistant target once, including answers beyond the first context."""
    first = 1
    while first < len(ids):
        if not mask[first]:
            first += 1
            continue
        stop = min(first + max(1, length // 2), len(ids))
        start = max(1, stop - length)
        inputs = ids[start - 1:stop - 1]
        labels = [ids[i] if i >= first and mask[i] else -1 for i in range(start, stop)]
        yield inputs, labels
        first = stop


def _score(directory, suites, device, length):
    import torch
    from nanochat.checkpoint_manager import build_model, find_last_step

    ckpt = str(directory / "ckpt")
    model, tokenizer, _ = build_model(ckpt, find_last_step(ckpt), device, "eval")
    if model.config.sequence_len < length or length < 1:
        raise core.UsageError("promotion context exceeds checkpoint limits")
    results = {}
    with torch.inference_mode():
        for name, cases in suites.items():
            total, count = 0.0, 0
            for case in cases:
                ids, mask = tokenizer.render_conversation(case, max_tokens=None)
                if len(mask) != len(ids) or not any(mask[1:]):
                    raise core.UsageError(f"missing assistant targets in {name}")
                for inputs, labels in _windows(ids, mask, length):
                    loss = model(torch.tensor([inputs], device=device),
                                 torch.tensor([labels], device=device), loss_reduction="sum")
                    total += float(loss)
                    count += sum(label != -1 for label in labels)
            if not count or not math.isfinite(total):
                raise core.UsageError(f"invalid promotion loss in {name}")
            results[name] = (total / count, count)
    return results


def _compare(before, after, fixed, recent):
    scores = {}
    for name in (*SETS, "recent"):
        champion, tokens = before[name]
        candidate, scored = after[name]
        delta = candidate - champion
        if not tokens or tokens != scored or not all(map(math.isfinite, (champion, candidate, delta))):
            raise core.UsageError(f"incomparable promotion losses for {name}")
        limit = recent if name == "recent" else fixed
        scores[name] = dict(champion=champion, candidate=candidate, tokens=tokens,
                            delta=delta, limit=limit, passed=delta <= limit)
    return dict(passed=all(s["passed"] for s in scores.values()), suites=scores)


def evaluate(profile, values, champion: Path, candidate: Path, recent: list[dict]) -> dict:
    """An invalid comparison is an error, never permission to switch versions."""
    try:
        fixed = float(values.get("INCR_FIXED_TOLERANCE", 0))
        limit = float(values.get("INCR_RECENT_TOLERANCE", 0))
        if not all(math.isfinite(n) and n >= 0 for n in (fixed, limit)):
            raise core.UsageError("promotion tolerances must be finite and nonnegative")
        suites = _suites(recent)
        length = int(values["SEQ_LEN"])
        device = resolve_device(values["DEVICE"])
        # Native checkpoint loaders may print diagnostics. Keep CLI stdout JSON-only.
        with redirect_stdout(sys.stderr):
            core.ensure_source()
            core._prepare_loader(profile)
            before = _score(champion, suites, device, length)
            after = _score(candidate, suites, device, length)
        return _compare(before, after, fixed, limit)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AssertionError, RuntimeError) as exc:
        raise core.UsageError(f"promotion comparison incomplete: {exc}") from exc
