"""The stable stage, profile, fixture and metrics contract."""
from __future__ import annotations

import json
import os
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STAGES = json.loads((ROOT / "stages/stages.yaml").read_text())["stages"]
BY_NAME = {stage["name"]: stage for stage in STAGES}


class UsageError(Exception):
    pass


def home() -> Path:
    return Path(os.environ.get("NANOPIPE_HOME", "./.nanopipe"))


def profile_values(name: str) -> dict[str, str]:
    path = ROOT / "profiles" / f"{name}.env"
    if not path.is_file():
        raise UsageError(f"unknown profile: {name}")
    values = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            if "=" not in line:
                raise UsageError(f"invalid profile line: {line}")
            key, value = line.split("=", 1)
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


def fixture(profile: str) -> None:
    profile_values(profile)
    base = home()
    data = base / "data" / profile
    data.mkdir(parents=True, exist_ok=True)
    (data / "shard-000.jsonl").write_text('{"text":"tiny fixture"}\n')
    (data / "manifest.json").write_text(json.dumps({"shards": ["shard-000.jsonl"], "fixture": True}) + "\n")
    tokenizer = base / "tokenizer" / profile
    tokenizer.mkdir(parents=True, exist_ok=True)
    rng = random.Random(int(profile_values(profile)["SEED"]))
    (tokenizer / "tokenizer.json").write_text(json.dumps({"vocab": {"<pad>": 0, "<eos>": 1}, "init": rng.randrange(2**32), "fixture": True}) + "\n")
    for stage in STAGES:
        directory = stage_dir(stage["name"], profile)
        checkpoint = directory / "ckpt"
        checkpoint.mkdir(parents=True, exist_ok=True)
        (checkpoint / "model.pt").write_bytes(bytes(rng.randrange(256) for _ in range(16)))
        (directory / "DONE").write_text("fixture\n")


def run_stage(name: str, profile: str, seed: int | None = None) -> int:
    try:
        stage = BY_NAME[name]
        values = profile_values(profile)
        seed = int(values["SEED"]) if seed is None else int(seed)
        input_name = stage["input_stage"]
        input_path = stage_dir(input_name, profile) if input_name else home() / ("data" if name == "tokenizer" else "runs") / profile
        if input_name and not (input_path / "DONE").is_file():
            raise UsageError(f"{name}: missing input DONE: {input_path / 'DONE'}")
        if name == "tokenizer" and not (home() / "data" / profile / "manifest.json").is_file():
            raise UsageError(f"tokenizer: missing input manifest: {input_path / 'manifest.json'}")
        if name == "pretrain" and not (home() / "tokenizer" / profile / "tokenizer.json").is_file():
            raise UsageError("pretrain: missing tokenizer files")
        # Device selection is strict for explicit CUDA, including ROCm's torch.cuda API.
        device = values["DEVICE"]
        torch_version = None
        if device != "cpu":
            try:
                import torch
                available = torch.cuda.is_available()
                torch_version = torch.__version__
            except ImportError:
                available = False
            if device == "cuda" and not available:
                raise UsageError("CUDA/ROCm device requested but unavailable")
            device = "cuda" if available else "cpu"
        directory = stage_dir(name, profile)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "DONE").unlink(missing_ok=True)
        started_ts = time.time()
        started = datetime.fromtimestamp(started_ts, timezone.utc).isoformat()
        (directory / "ckpt").mkdir(exist_ok=True)
        # S1 is a contract stub. Later stories replace this with real stage work.
        rng = random.Random(seed)
        (directory / "ckpt" / "model.pt").write_bytes(bytes(rng.randrange(256) for _ in range(16)))
        (directory / "log.txt").write_text(f"{name} contract stub\n")
        finished_ts = time.time()
        metrics = {
            "stage": name, "profile": profile, "seed": seed, "input": str(input_path),
            "started": started, "finished": datetime.fromtimestamp(finished_ts, timezone.utc).isoformat(),
            "wall_s": finished_ts - started_ts, "device": device,
            "torch": torch_version, "peak_mem_bytes": 0, "metrics": {"stub": 1},
        }
        (directory / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
        (directory / "DONE").write_text("ok\n")
        return 0
    except (UsageError, ValueError) as exc:
        print(f"nanopipe: {exc}", file=sys.stderr)
        return 2
