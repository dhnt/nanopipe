"""Stage 00-eval: evaluate any nanochat checkpoint and write metrics.json with a fixed key set.

The checkpoint is a run directory holding `ckpt/` (nanochat checkpoint_manager format), chosen by
the `run_dir` argument, else `NANOPIPE_EVAL_RUN`, else the profile's pretrain run.
Profile keys (all optional): EVAL_GENERAL (comma list of core,gsm8k,humaneval,mbpp; default none),
EVAL_GENERAL_LIMIT, EVAL_DOMAIN_LIMIT, EVAL_MAX_NEW_TOKENS, EVAL_SPLIT (heldout|train).
"""
from __future__ import annotations

import contextlib
import json
import os
import sys
from pathlib import Path

from .. import core
from ..offline import OfflineError
from ..eval import general, judges, tasks
from ..eval.generate import Generator

SUITES = general.GENERAL + tasks.SETS
METRIC_KEYS = tuple(k for s in SUITES for k in (f"{s}_score", f"{s}_n")) + (
    "bashsharp_check_rate", "split", "params", "max_new_tokens", "skipped", "domain_manifest_sha256")


def _checkpoint_dir(run_dir: Path) -> Path:
    if (run_dir / "ckpt").is_dir():
        return run_dir / "ckpt"
    if list(run_dir.glob("model_*.pt")):
        return run_dir
    raise core.UsageError(f"eval: no checkpoint (ckpt/model_*.pt) under {run_dir}")


def _load(ckpt: Path, profile: str, device: str):
    core.ensure_source()
    import torch
    from nanochat.checkpoint_manager import build_model, find_last_step
    core._prepare_loader(profile)
    return build_model(str(ckpt), find_last_step(str(ckpt)), torch.device(device), "eval")


def evaluate(run_dir: Path, profile: str, values: dict, device: str, metrics: dict) -> None:
    ckpt = _checkpoint_dir(run_dir)
    max_new = int(values.get("EVAL_MAX_NEW_TOKENS", 256))
    split = values.get("EVAL_SPLIT", "heldout")
    domain_limit = int(values.get("EVAL_DOMAIN_LIMIT", 0))
    general_limit = int(values.get("EVAL_GENERAL_LIMIT", 0))
    if general_limit < 0:
        raise core.UsageError("eval: EVAL_GENERAL_LIMIT must be non-negative")
    wanted = [s for s in values.get("EVAL_GENERAL", "").split(",") if s]
    unknown = set(wanted) - set(general.GENERAL)
    if unknown:
        raise core.UsageError(f"eval: unknown EVAL_GENERAL suites: {sorted(unknown)}")
    model, tokenizer, _ = _load(ckpt, profile, device)
    model.eval()
    skipped: dict[str, str] = {}
    metrics.update({k: None for k in METRIC_KEYS})
    for s in SUITES:
        metrics[f"{s}_n"] = 0
    metrics.update(split=split, max_new_tokens=max_new, skipped=skipped,
                   params=sum(p.numel() for p in model.parameters()),
                   domain_manifest_sha256=tasks.verify_manifest()["heldout_sha256"])
    generate = Generator(model, tokenizer, max_new)

    import torch
    total = len(general.GENERAL) + len(tasks.SETS)
    with torch.no_grad():
        for done, suite in enumerate(general.GENERAL, 1):
            if suite not in wanted:
                skipped[suite] = "not requested (EVAL_GENERAL)"
                continue
            control = core.progress(done - 1, total, suite=suite)
            core.act(control)  # no resume point: pause ends as stopped
            try:
                if suite == "core":
                    score, n = general.run_core(model, tokenizer, device, general_limit, profile=profile, values=values)
                else:
                    score, n = getattr(general, f"run_{suite}")(generate, general_limit, profile=profile, values=values)
                metrics[f"{suite}_score"], metrics[f"{suite}_n"] = score, n
            except OfflineError:
                raise
            except Exception as exc:  # no network / data not cached / missing dependency
                skipped[suite] = f"{type(exc).__name__}: {str(exc)[:120]}"
        for done, suite in enumerate(tasks.SETS, len(general.GENERAL) + 1):
            control = core.progress(done - 1, total, suite=suite)
            core.act(control)  # no resume point: pause ends as stopped
            rows = tasks.load_set(suite, split)
            if domain_limit:
                rows = rows[:domain_limit]
            if suite == "todo":
                skipped[suite] = "blocked by bashy issue 47152899 (fresh-HOME self-clone)"
                continue
            elif not judges.bashy_available() and suite == "bashsharp":
                skipped[suite] = "bashy not on PATH"
                continue
            else:
                judge = judges.JUDGES[suite]
            results = [judge(row, generate(row["prompt"])) for row in rows]
            metrics[f"{suite}_n"] = len(results)
            metrics[f"{suite}_score"] = sum(r["ok"] for r in results) / max(len(results), 1)
            if suite == "bashsharp":
                metrics["bashsharp_check_rate"] = sum(r["check"] for r in results) / max(len(results), 1)
        control = core.progress(total, total)
        core.act(control)  # no resume point: pause ends as stopped


@core.controlled
def run(profile: str, seed: int | None = None, run_dir: str | None = None, quiet: bool = False) -> int:
    try:
        values = core.profile_values(profile)
        seed = int(values["SEED"]) if seed is None else int(seed)
        source = run_dir or os.environ.get("NANOPIPE_EVAL_RUN") or str(core.stage_dir("pretrain", profile))
        input_path = Path(source)
        if not input_path.is_dir():
            raise core.UsageError(f"eval: checkpoint run directory not found: {input_path}")
        _checkpoint_dir(input_path)
        from ..device import resolve_device
        import torch
        torch.manual_seed(seed)
        device = str(resolve_device(values["DEVICE"]))
        # nanochat prints progress to stdout; keep stdout for the JSON result only.
        with contextlib.redirect_stdout(sys.stderr), core.stage_run("eval", profile, seed, input_path, device) as metrics:
            evaluate(input_path, profile, values, device, metrics)
        directory = core.stage_dir("eval", profile)
        (directory / "log.txt").write_text(f"eval of {input_path.name}: " + json.dumps(
            {k: v for k, v in metrics.items() if k.endswith("_score")}) + "\n", encoding="utf-8")
        if not quiet:
            print(json.dumps(json.loads((directory / "metrics.json").read_text(encoding="utf-8"))))
        return 0
    except (core.UsageError, ValueError, RuntimeError, FileNotFoundError, ImportError, OSError) as exc:
        __import__("nanopipe.core", fromlist=["report_error"]).report_error(exc)
        return 2
