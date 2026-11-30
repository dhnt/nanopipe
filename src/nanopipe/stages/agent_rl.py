"""Stage 10 (agent-rl): multi-turn RL against sandboxed shell, Bash# and bashy todo/sprint tasks.

Reads the stage-09 checkpoint, measures its sandbox task pass rate, trains with group-relative
policy gradients over multi-turn episodes (one-step to multi-step curriculum, bounded turns and
tokens), measures again, and writes the checkpoint plus metrics with the pass-rate delta.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from nanopipe.core import controlled


def _body(profile: str, seed: int, device: str, values: dict[str, str], run_dir: Path) -> dict:
    import torch
    from nanopipe import core
    from nanopipe.agent_rl.env import Environment, Limits
    from nanopipe.agent_rl.policy import ModelPolicy
    from nanopipe.agent_rl.reward import load_reward_model
    from nanopipe.agent_rl.sandbox import BACKENDS, SandboxConfig, open_sandbox, probe_store
    from nanopipe.agent_rl.tasks import STORE, available_tasks, load_tasks
    from nanopipe.agent_rl.train import TrainConfig, evaluate, train
    from nanochat.engine import Engine

    log_path = run_dir / "agent_rl.log"
    log_path.write_text("", encoding="utf-8")

    def log(line: str) -> None:
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(f"{time.strftime('%H:%M:%S')} {line}\n")

    sandbox_cfg = SandboxConfig.from_profile(values)
    limits = Limits.from_profile(values)
    config = TrainConfig.from_profile(values)
    torch.manual_seed(seed)
    model, tokenizer, meta = core.load_checkpoint("rlvr", profile, device)
    log(f"loaded stage-09 checkpoint on {device}; sandbox={sandbox_cfg.backend} shell={sandbox_cfg.shell}")

    all_tasks = load_tasks()
    store_available = None
    if any(STORE in t.requires and t.level <= config.max_level for t in all_tasks):
        probe = probe_store(sandbox_cfg)
        store_available = probe.ok
        log(f"bashy store probe: ok={probe.ok} exit={probe.exit_code} timed_out={probe.timed_out} wall={probe.wall_s:.1f}s")
    tasks, unavailable = available_tasks(all_tasks, config.max_level, bool(store_available))
    if not tasks:
        raise RuntimeError("agent-rl: no sandbox tasks available for this profile")
    with open_sandbox(sandbox_cfg) as sandbox:
        shell_check = sandbox.run("echo ready")
    if not shell_check.ok:
        raise RuntimeError(f"agent-rl: sandbox shell check failed: {shell_check.stderr.strip()}")

    env = Environment(tokenizer, sandbox_cfg, limits)
    reward_model = load_reward_model(profile, device) if any(t.open_ended for t in tasks) else None
    log(f"tasks: {len(tasks)} usable, {len(unavailable)} unavailable; reward model: {getattr(reward_model, 'name', None)}")

    engine = Engine(model, tokenizer)
    eval_policy = ModelPolicy(engine, config.eval_temperature, config.top_k, seed + 1)
    before = evaluate(env, tasks, eval_policy, config.eval_samples, "before", log)
    trained = train(model, tokenizer, env, tasks, config, reward_model, seed, log)
    after = evaluate(env, tasks, eval_policy, config.eval_samples, "after", log)
    core.save_checkpoint("agent-rl", profile, model, meta)

    with (run_dir / "episodes.jsonl").open("w", encoding="utf-8") as handle:
        for record in before.pop("records") + trained.pop("records") + after.pop("records"):
            handle.write(json.dumps(record) + "\n")
    backend = BACKENDS[sandbox_cfg.backend]
    return {
        "sandbox": {"backend": sandbox_cfg.backend, "shell": sandbox_cfg.shell, "network": backend.network,
                    "unsafe": backend.unsafe, "image": sandbox_cfg.image, "home_seed": list(sandbox_cfg.home_seed),
                    "command_timeout_s": sandbox_cfg.timeout_s},
        "limits": {"max_turns": limits.max_turns, "max_new_tokens": limits.max_new_tokens,
                   "max_episode_tokens": limits.max_episode_tokens},
        "config": {"steps": config.steps, "group_size": config.group_size, "tasks_per_step": config.tasks_per_step,
                   "max_level": config.max_level, "temperature": config.temperature, "eval_samples": config.eval_samples,
                   "eval_temperature": config.eval_temperature, "init_lr_frac": config.init_lr_frac},
        "tasks_total": len(all_tasks), "tasks_used": [t.id for t in tasks], "tasks_unavailable": [t.id for t in unavailable],
        "store_available": store_available,
        "reward_model": getattr(reward_model, "name", None),
        "open_ended_tasks": sum(t.open_ended for t in tasks),
        "pass_rate_before": before["pass_rate"], "pass_rate_after": after["pass_rate"],
        "pass_rate_delta": after["pass_rate"] - before["pass_rate"],
        "per_task_before": before["per_task"], "per_task_after": after["per_task"],
        "eval_episodes": before["episodes"] + after["episodes"],
        "train": trained,
    }


@controlled
def run(profile: str, seed: str | int | None, home_path: str) -> int:
    os.environ["NANOPIPE_HOME"] = home_path
    from nanopipe import core
    try:
        values = core.profile_values(profile)
        seed = int(values["SEED"]) if seed in (None, "") else int(seed)
        input_path = core.stage_dir("rlvr", profile)
        if not (input_path / "DONE").is_file():
            raise core.UsageError(f"agent-rl: missing input DONE: {input_path / 'DONE'}")
        core.ensure_source()
        from nanopipe.device import resolve_device
        device = str(resolve_device(values["DEVICE"]))
        run_dir = core.stage_dir("agent-rl", profile)
        with core.stage_run("agent-rl", profile, seed, input_path, device) as metrics:
            metrics.update(_body(profile, seed, device, values, run_dir))
        return 0
    except (core.UsageError, ValueError, RuntimeError, FileNotFoundError, ImportError, OSError) as exc:
        __import__("nanopipe.core", fromlist=["report_error"]).report_error(exc)
        return 2


def run_stage(profile: str, seed: int, device: str, input_path: Path, values: dict[str, str], metrics: dict) -> None:
    """Adapter for a shared stage runner (signature proposed by S8): fills ``metrics`` inside ``core.stage_run``."""
    from nanopipe import core
    if not (Path(input_path) / "DONE").is_file():
        raise core.UsageError(f"agent-rl: missing input DONE: {Path(input_path) / 'DONE'}")
    metrics.update(_body(profile, int(seed), device, values, core.stage_dir("agent-rl", profile)))
