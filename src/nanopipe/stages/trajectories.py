"""Stage 05a-trajectories: teacher rollouts in the sandbox -> SFT set, preference pairs, dataset card.

A side stage: it produces data for stages 06-08, not a checkpoint, so it is not in the numbered
checkpoint chain of stages/stages.yaml. Inputs: the profile's tokenizer and a task manifest.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from ..core import UsageError, act, controlled, home, profile_values, progress, stage_trace, tokenizer_dir
from ..source import ROOT, ensure_source
from ..trajectories.generate import (available_needs, count_tokens, dataset_card, episode_seed,
                                     preference_pairs, run_episode, sft_examples)
from ..trajectories.sandbox import SandboxError, make_sandbox
from ..trajectories.tasks import TaskError, load_tasks
from ..trajectories.teacher import FakeTeacher, OpenAITeacher, TeacherError

NAME = "trajectories"
DIRNAME = "05a-trajectories"
DEFAULTS = {
    "TRAJ_TEACHER": "qwen3-coder-30b-a3b-instruct",   # a cleared teacher id, or `fake`
    "TRAJ_TEACHER_URL": "http://127.0.0.1:8080/v1",    # llama-server default; ollama: http://127.0.0.1:11434/v1
    "TRAJ_TEACHER_SERVED_MODEL": "",                   # model name the server expects; default: the teacher id
    "TRAJ_TEACHER_ALLOW_NONLOCAL": "0",
    "TRAJ_SANDBOX": "oci",                             # oci | local (unsafe, fake teacher only)
    "TRAJ_OCI_IMAGE": "",
    "TRAJ_TASKS": "data/trajectories/tasks.jsonl",     # relative to the repository root
    "TRAJ_HELDOUT": "",                                # optional manifest of held-out ids / prompt hashes
    "TRAJ_DOMAINS": "bash,bashsharp,todo",
    "TRAJ_SAMPLES": "2",
    "TRAJ_MAX_TASKS": "0",                             # 0 = all
    "TRAJ_MAX_TURNS": "6",
    "TRAJ_CMD_TIMEOUT": "30",
    "TRAJ_TEMPERATURE": "0.8",
    "TRAJ_MAX_NEW_TOKENS": "512",
}


def run_dir(profile: str) -> Path:
    return home() / "runs" / profile / DIRNAME


def settings(profile: str, overrides: dict[str, str] | None = None) -> dict[str, str]:
    """Profile keys with defaults; an override (the caller's TRAJ_* environment) wins."""
    values = profile_values(profile)
    overrides = os.environ if overrides is None else overrides
    cfg = {key: overrides.get(key, values.get(key, default)) for key, default in DEFAULTS.items()}
    return cfg | {"SEED": values["SEED"], "SEQ_LEN": values["SEQ_LEN"], "API_KEY": overrides.get("TRAJ_TEACHER_API_KEY", "")}


def parse_overrides(text: str) -> dict[str, str]:
    """`KEY=value` lines as printed by `env`, keeping TRAJ_* only."""
    pairs = (line.split("=", 1) for line in text.splitlines() if "=" in line)
    return {key: value for key, value in pairs if key.startswith("TRAJ_")}


def _path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def _display(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return path.name


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def generate(profile: str, seed: int | None = None, overrides: dict[str, str] | None = None) -> dict:
    cfg = settings(profile, overrides)
    seed = int(cfg["SEED"]) if seed is None else int(seed)
    tokenizer_path = tokenizer_dir(profile)
    if not (tokenizer_path / "tokenizer.pkl").is_file():
        raise UsageError(f"{NAME}: missing tokenizer input: {tokenizer_path / 'tokenizer.pkl'}")
    tasks_path = _path(cfg["TRAJ_TASKS"])
    heldout_path = _path(cfg["TRAJ_HELDOUT"]) if cfg["TRAJ_HELDOUT"] else None
    domains = {d.strip() for d in cfg["TRAJ_DOMAINS"].split(",") if d.strip()}
    tasks, counts = load_tasks(tasks_path, heldout_path, domains, int(cfg["TRAJ_MAX_TASKS"]))
    if not tasks:
        raise UsageError(f"{NAME}: no training tasks in {tasks_path}")
    held_ids, held_hashes = counts.pop("heldout_ids"), counts.pop("heldout_hashes")

    sandbox = make_sandbox(cfg["TRAJ_SANDBOX"], cfg["TRAJ_OCI_IMAGE"])
    if cfg["TRAJ_TEACHER"] == "fake":
        teacher = FakeTeacher(tasks)
    else:
        if sandbox.unsafe:
            raise UsageError(f"{NAME}: the local runner is unsafe and only allowed with TRAJ_TEACHER=fake; use TRAJ_SANDBOX=oci")
        teacher = OpenAITeacher(cfg["TRAJ_TEACHER"], cfg["TRAJ_TEACHER_URL"], cfg["TRAJ_TEACHER_SERVED_MODEL"] or cfg["TRAJ_TEACHER"],
                                temperature=float(cfg["TRAJ_TEMPERATURE"]), max_new_tokens=int(cfg["TRAJ_MAX_NEW_TOKENS"]),
                                allow_nonlocal=cfg["TRAJ_TEACHER_ALLOW_NONLOCAL"] == "1",
                                api_key=cfg["API_KEY"])
    sandbox.check()
    teacher.check()

    ensure_source()
    import torch
    from nanochat.tokenizer import RustBPETokenizer
    tokenizer = RustBPETokenizer.from_directory(str(tokenizer_path))

    directory = run_dir(profile)
    directory.mkdir(parents=True, exist_ok=True)
    with stage_trace(NAME, profile, seed=seed, input=_display(tasks_path), device="cpu"):
        (directory / "DONE").unlink(missing_ok=True)
        started = time.time()
        samples, max_turns, timeout = int(cfg["TRAJ_SAMPLES"]), int(cfg["TRAJ_MAX_TURNS"]), float(cfg["TRAJ_CMD_TIMEOUT"])
        needs = available_needs(tasks, sandbox)
        runnable = [t for t in tasks if all(needs[n] for n in t["needs"])]
        log = [f"teacher={teacher.name} sandbox={sandbox.name} tasks={len(tasks)} runnable={len(runnable)} samples={samples} seed={seed}",
               *(f"need {need}: {'ok' if ok else 'MISSING'}" for need, ok in needs.items())]
        trajectories = []
        for task in runnable:
            for sample in range(samples):
                t = run_episode(task, teacher, sandbox, sample=sample, seed=episode_seed(seed, task["id"], sample),
                                max_turns=max_turns, cmd_timeout=timeout)
                t["n_tokens"] = count_tokens(tokenizer, t)
                trajectories.append(t)
                control = progress(len(trajectories), len(runnable) * samples,
                                   passed=lambda: sum(x["passed"] for x in trajectories))
                act(control)  # no resume point: pause ends as stopped
                log.append(f'{t["id"]} steps={len(t["steps"])} passed={t["passed"]} tokens={t["n_tokens"]}' + (f' error={t["error"]}' if t["error"] else ""))

        labelled = [t for t in trajectories if not t["error"]]
        sft = sft_examples(labelled)
        pairs = preference_pairs(labelled)
        leaks = sum(1 for t in trajectories if t["task_id"] in held_ids or t["prompt_sha256"] in held_hashes or t["split"] != "train")
        if leaks:
            raise RuntimeError(f"{NAME}: {leaks} held-out episode(s) reached the output; refusing to write the set")
        passed = sum(t["passed"] for t in labelled)
        tokens = [t["n_tokens"] for t in sft]
        description = sandbox.describe()
        metrics = {
            **counts,
            "tasks_skipped_missing_tool": len(tasks) - len(runnable),
            "episodes": len(trajectories), "episodes_error": len(trajectories) - len(labelled),
            "passed": passed, "failed": len(labelled) - passed,
            "pass_rate": passed / len(labelled) if labelled else 0.0,
            "sft_examples": len(sft), "pairs": len(pairs), "tasks_with_pair": len({p["task_id"] for p in pairs}),
            "commands_run": sum(len(t["steps"]) for t in trajectories),
            "mean_turns": sum(len(t["steps"]) for t in labelled) / len(labelled) if labelled else 0.0,
            "invalid_turns": sum(t["invalid_turns"] for t in trajectories),
            "sft_tokens_mean": sum(tokens) / len(tokens) if tokens else 0.0, "sft_tokens_max": max(tokens, default=0),
            "sft_over_seq_len": sum(n > int(cfg["SEQ_LEN"]) for n in tokens),
            "heldout_leaks": leaks,
            "sandbox_unsafe": int(sandbox.unsafe), "network_isolated": int(description["network_isolated"]),
            "teacher_fake": int(teacher.name == "fake"),
        }
        if os.environ.get("NANOPIPE_IMPL"):
            metrics["impl"] = os.environ["NANOPIPE_IMPL"]
        by_domain = {}
        for t in labelled:
            d = by_domain.setdefault(t["domain"], {"episodes": 0, "passed": 0, "failed": 0})
            d["episodes"] += 1
            d["passed" if t["passed"] else "failed"] += 1
        finished = time.time()
        stamp = lambda ts: datetime.fromtimestamp(ts, timezone.utc).isoformat()
        info = {
            "profile": profile, "seed": seed, "generated": stamp(finished), "teacher_name": teacher.name,
            "teacher": teacher.identity, "sandbox": description, "tasks_file": _display(tasks_path),
            "tasks_sha256": hashlib.sha256(tasks_path.read_bytes()).hexdigest(),
            "heldout_file": _display(heldout_path) if heldout_path else None, "split": "train",
            "samples": samples, "max_turns": max_turns, "cmd_timeout": timeout, "temperature": cfg["TRAJ_TEMPERATURE"],
            "max_new_tokens": cfg["TRAJ_MAX_NEW_TOKENS"], "tools": needs, "domains": by_domain, "metrics": metrics,
        }
        _write_jsonl(directory / "trajectories.jsonl", trajectories)
        _write_jsonl(directory / "sft.jsonl", sft)
        _write_jsonl(directory / "pairs.jsonl", pairs)
        (directory / "card.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
        (directory / "dataset_card.md").write_text(dataset_card(info), encoding="utf-8")
        (directory / "log.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
        record = {
            "stage": NAME, "profile": profile, "seed": seed, "input": _display(tasks_path),
            "started": stamp(started), "finished": stamp(finished), "wall_s": finished - started,
            "device": "cpu", "torch": torch.__version__, "peak_mem_bytes": 0, "metrics": metrics,
        }
        (directory / "metrics.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        (directory / "DONE").write_text("ok\n", encoding="utf-8")
        return record


@controlled
def run(profile: str, seed: int | None = None, overrides: dict[str, str] | None = None) -> int:
    try:
        generate(profile, seed, overrides)
        return 0
    except (UsageError, TaskError, TeacherError, SandboxError, ValueError, RuntimeError, OSError, ImportError) as exc:
        __import__("nanopipe.core", fromlist=["report_error"]).report_error(exc)
        return 2
