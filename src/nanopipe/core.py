"""Shared stage paths, fixture, checkpoint and run artifact contract."""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .source import ROOT, ensure_source

STAGES = json.loads((ROOT / "stages/stages.yaml").read_text(encoding="utf-8"))["stages"]
BY_NAME = {stage["name"]: stage for stage in STAGES}


def report_error(exc: BaseException) -> None:
    """One error line for the user; the full traceback too when NANOPIPE_DEBUG is set."""
    if os.environ.get("NANOPIPE_DEBUG"):
        import traceback
        traceback.print_exception(exc)
    print(f"nanopipe: {exc}", file=sys.stderr)


class UsageError(Exception):
    pass


def home() -> Path:
    return Path(os.environ.get("NANOPIPE_HOME", "./.nanopipe"))


OVERRIDE_PREFIXES = ("DATA_", "TOKENIZER_", "PRETRAIN_", "MIDTRAIN_", "LONGCTX_", "TRAJ_", "SFT_", "RM_",
                     "DPO_", "RLVR_", "AGENT_RL_", "DISTILL_", "RELEASE_", "EVAL_", "MODEL_")


def profile_values(name: str) -> dict[str, str]:
    path = ROOT / "profiles" / f"{name}.env"
    if not path.is_file():
        raise UsageError(f"unknown profile: {name}")
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            if "=" not in line:
                raise UsageError(f"invalid profile line: {line}")
            key, value = line.split("=", 1)
            values[key] = value
    # An environment variable overrides the profile for any key the profile names, and for any
    # stage-prefixed key (so a run can set, say, RM_JUDGE_MODEL without editing the profile).
    for key, value in os.environ.items():
        if value and (key in values or key.startswith(OVERRIDE_PREFIXES)):
            values[key] = value
    for key in ("DEPTH", "SEQ_LEN", "TOKENS", "STEPS", "BATCH_SIZE", "SEED", "DEVICE"):
        if key not in values:
            raise UsageError(f"profile {name} missing {key}")
    if values["DEVICE"] not in ("auto", "cpu", "cuda"):
        raise UsageError("DEVICE must be auto, cpu or cuda")
    return values


def stage_dir(name: str, profile: str) -> Path:
    stage = BY_NAME[name]
    return home() / "runs" / profile / f'{stage["number"]:02d}-{name}'


def data_dir(profile: str) -> Path:
    return home() / "data" / profile


def tokenizer_dir(profile: str) -> Path:
    return home() / "tokenizer" / profile


def checkpoint_dir(name: str, profile: str) -> Path:
    return stage_dir(name, profile) / "ckpt"


def _prepare_loader(profile: str) -> None:
    # nanochat's loader gets its tokenizer from NANOCHAT_BASE_DIR/tokenizer.
    base = home().resolve() / "nanochat" / profile
    target = base / "tokenizer"
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy2(tokenizer_dir(profile) / "tokenizer.pkl", target / "tokenizer.pkl")
    os.environ["NANOCHAT_BASE_DIR"] = str(base)


def load_checkpoint(name: str, profile: str, device="cpu"):
    ensure_source()
    import torch
    from nanochat.checkpoint_manager import build_model, find_last_step
    _prepare_loader(profile)
    path = checkpoint_dir(name, profile)
    return build_model(str(path), find_last_step(str(path)), torch.device(device), "eval")


def save_checkpoint(name: str, profile: str, model, meta: dict) -> None:
    ensure_source()
    from nanochat.checkpoint_manager import save_checkpoint as nanochat_save
    nanochat_save(str(checkpoint_dir(name, profile)), 0, model.state_dict(), None, meta)


@contextmanager
def stage_run(name: str, profile: str, seed: int, input_path: Path, device: str):
    import torch
    directory = stage_dir(name, profile)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "DONE").unlink(missing_ok=True)
    (directory / "log.txt").unlink(missing_ok=True)
    started_ts = time.time()
    metrics = {}
    try:
        yield metrics
        finished_ts = time.time()
        record = {
            "stage": name, "profile": profile, "seed": seed, "input": str(input_path),
            "started": datetime.fromtimestamp(started_ts, timezone.utc).isoformat(),
            "finished": datetime.fromtimestamp(finished_ts, timezone.utc).isoformat(),
            "wall_s": finished_ts - started_ts, "device": device,
            "torch": torch.__version__,
            "peak_mem_bytes": torch.cuda.max_memory_allocated() if device == "cuda" else 0,
            "metrics": metrics,
        }
        if not (directory / "log.txt").is_file():  # a stage implementation may write its own
            summary = "contract stub completed" if metrics.get("stub") else "completed"
            (directory / "log.txt").write_text(f"{name} {summary}\n", encoding="utf-8")
        (directory / "metrics.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        (directory / "DONE").write_text("ok\n", encoding="utf-8")
    except BaseException:
        (directory / "DONE").unlink(missing_ok=True)
        raise


FIXTURE_TEXT = [
    "A small model reads a short document and predicts the next word.",
    "The bash shell runs commands. A test checks the output of a command.",
    "A pipeline has data, tokenizer, model, evaluation, and release stages.",
    "A good program reports errors clearly and records its results.",
] * 16


def fixture(profile: str) -> None:
    if profile != "tiny":
        raise UsageError("fixture is limited to the tiny CPU profile")
    values = profile_values(profile)
    ensure_source()
    import pyarrow as pa
    import pyarrow.parquet as pq
    import torch
    from nanochat.gpt import GPT, GPTConfig
    from nanochat.tokenizer import RustBPETokenizer

    data = data_dir(profile)
    data.mkdir(parents=True, exist_ok=True)
    for i, rows in enumerate((FIXTURE_TEXT[:-4], FIXTURE_TEXT[-4:])):
        pq.write_table(pa.table({"text": rows}), data / f"shard_{i:05d}.parquet")
    (data / "manifest.json").write_text(json.dumps({"shards": ["shard_00000.parquet", "shard_00001.parquet"], "fixture": True}) + "\n", encoding="utf-8")
    tok = RustBPETokenizer.train_from_iterator(iter(FIXTURE_TEXT), 512)
    tok.save(str(tokenizer_dir(profile)))
    # A small real GPT, initialized and saved through nanochat's checkpoint manager.
    torch.manual_seed(int(values["SEED"]))
    config = GPTConfig(sequence_len=int(values["SEQ_LEN"]), vocab_size=tok.get_vocab_size(),
                       n_layer=int(values["DEPTH"]), n_head=2, n_kv_head=2, n_embd=48,
                       window_pattern="L")
    with torch.device("meta"):
        model = GPT(config)
    model.to_empty(device="cpu")
    model.init_weights()
    meta = {"model_config": asdict(config), "fixture": True}
    for stage in STAGES:
        name = stage["name"]
        directory = stage_dir(name, profile)
        directory.mkdir(parents=True, exist_ok=True)
        if stage["number"] >= 3:
            save_checkpoint(name, profile, model, meta)
        if name == "rm":
            # A random-init stage-07 reward head on the same backbone, so stages 08-10 can be
            # tested against the real reward-model API without running stage 07 first.
            from .rm.model import RewardHeadSpec, RewardModel
            from .stages.rm import save_reward_model
            save_reward_model(profile, RewardModel(model, RewardHeadSpec(n_embd=config.n_embd)), meta)
        (directory / "DONE").write_text("fixture\n", encoding="utf-8")


def stage_handler(name: str):
    """A stage implementation, if `nanopipe.stages.<name>` ships one, else None.

    A stage module opts in by exporting
    `run_stage(profile, seed, device, input_path, values, metrics)`, called
    inside `stage_run` in place of the contract stub. The stub stays the
    fallback for stages whose story has not landed yet.
    """
    import importlib
    import importlib.util

    target = f"{__package__}.stages.{name.replace('-', '_')}"
    try:
        if importlib.util.find_spec(target) is None:
            return None
    except ModuleNotFoundError:
        return None
    return getattr(importlib.import_module(target), "run_stage", None)


def _input_path(name: str, profile: str) -> Path:
    if name == "data":
        return home()
    if name == "tokenizer":
        return data_dir(profile)
    if name == "pretrain":
        return tokenizer_dir(profile)
    stage = BY_NAME[name]
    return stage_dir(stage["input_stage"], profile) if stage["input_stage"] else home()


def run_stage(name: str, profile: str, seed: int | None = None) -> int:
    if name == "eval":  # S2: the eval stage lives in nanopipe.stages.eval
        from .stages.eval import run
        return run(profile, seed, quiet=True)
    try:
        if name not in BY_NAME:
            raise UsageError(f"unknown stage: {name}")
        values = profile_values(profile)
        seed = int(values["SEED"]) if seed is None else int(seed)
        input_path = _input_path(name, profile)
        if name in ("data", "tokenizer"):
            from filelock import FileLock
            if name == "data":
                from .stages.data import run_stage as handler
            else:
                from .stages.tokenizer import run_stage as handler
            with FileLock(str(data_dir(profile).parent / f".{profile}.lock")):
                with stage_run(name, profile, seed, input_path, "cpu") as metrics:
                    handler(profile=profile, seed=seed, device="cpu", input_path=input_path,
                            values=values, metrics=metrics)
                return 0
        if name == "pretrain":
            if not (input_path / "tokenizer.pkl").is_file() or not (data_dir(profile) / "manifest.json").is_file():
                raise UsageError(f"{name}: missing tokenizer or data input")
        elif BY_NAME[name]["input_stage"] and not (input_path / "DONE").is_file():
            raise UsageError(f"{name}: missing input DONE: {input_path / 'DONE'}")
        if name not in ("eval", "data", "tokenizer"):
            ensure_source()
        from .device import resolve_device
        device = str(resolve_device(values["DEVICE"]))
        handler = stage_handler(name)
        with stage_run(name, profile, seed, input_path, device) as metrics:
            if handler is not None:
                handler(profile=profile, seed=seed, device=device, input_path=input_path,
                        values=values, metrics=metrics)
            elif name == "pretrain":
                # A real initialization; training is implemented in S4.
                model, _, meta = load_checkpoint("pretrain", profile, device)
                save_checkpoint(name, profile, model, meta)
                metrics["stub"] = 1
            elif name == "midtrain":
                from nanopipe.stages.midtrain import run as run_midtrain
                metrics.update(run_midtrain(profile, seed))
            elif name == "longctx":
                from nanopipe.stages.longctx import run as run_longctx
                metrics.update(run_longctx(profile, seed))
            elif BY_NAME[name]["number"] >= 4:
                # Passthrough stub for a stage that has no implementation yet.
                model, _, meta = load_checkpoint(BY_NAME[name]["input_stage"], profile, device)
                save_checkpoint(name, profile, model, meta)
                metrics["stub"] = 1
        return 0
    except (UsageError, ValueError, RuntimeError, FileNotFoundError, ImportError, OSError) as exc:
        report_error(exc)
        return 2
