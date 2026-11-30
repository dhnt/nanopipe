"""Group-relative policy gradient over multi-turn sandbox episodes.

# Origin: https://github.com/karpathy/nanochat @ 92d63d4e8bb4df75c3b71618f31ddde2378b2bcd (MIT)
# Derived from scripts/chat_rl.py (mean-baseline advantages, token-level policy-gradient loss,
# padding of rollouts, linear learning-rate ramp-down). See NOTICE and THIRD_PARTY.md.
# Changes: multi-turn episodes with masked observations, dynamic sampling (groups without reward
# variance are dropped, DAPO), and group-normalized reward-model scores for open-ended tasks.

On policy, one optimizer step per batch of rollouts, so the PPO ratio is 1 and clipping (and
DAPO's clip-higher) has no effect; it is left to stage 09, which trains for more steps per batch.
"""
from __future__ import annotations

import contextlib
import random
import time
from dataclasses import dataclass

from ..core import act, progress
from .env import Environment, Episode, Policy
from .policy import ModelPolicy
from .reward import RewardModel, group_normalize
from .tasks import Task, curriculum_pool, unlocked_level


@dataclass(frozen=True)
class TrainConfig:
    steps: int = 2
    group_size: int = 2
    tasks_per_step: int = 2
    max_level: int = 2
    temperature: float = 1.0
    top_k: int = 50
    eval_samples: int = 1
    eval_temperature: float = 0.0
    init_lr_frac: float = 0.05
    embedding_lr: float = 0.2
    unembedding_lr: float = 0.004
    matrix_lr: float = 0.02
    weight_decay: float = 0.0
    compile: bool = False   # nanochat compiles the Muon update; eager by default (no inductor toolchain on CPU)

    @classmethod
    def from_profile(cls, values: dict[str, str]) -> "TrainConfig":
        get = values.get
        return cls(steps=int(get("AGENT_RL_STEPS", values["STEPS"])), group_size=int(get("AGENT_RL_GROUP_SIZE", "2")),
                   tasks_per_step=int(get("AGENT_RL_TASKS_PER_STEP", "2")), max_level=int(get("AGENT_RL_MAX_LEVEL", "2")),
                   temperature=float(get("AGENT_RL_TEMPERATURE", "1.0")), top_k=int(get("AGENT_RL_TOP_K", "50")),
                   eval_samples=int(get("AGENT_RL_EVAL_SAMPLES", "1")), eval_temperature=float(get("AGENT_RL_EVAL_TEMPERATURE", "0")),
                   init_lr_frac=float(get("AGENT_RL_INIT_LR_FRAC", "0.05")), embedding_lr=float(get("AGENT_RL_EMBEDDING_LR", "0.2")),
                   unembedding_lr=float(get("AGENT_RL_UNEMBEDDING_LR", "0.004")), matrix_lr=float(get("AGENT_RL_MATRIX_LR", "0.02")),
                   weight_decay=float(get("AGENT_RL_WEIGHT_DECAY", "0")), compile=get("AGENT_RL_COMPILE", "0") == "1")


def assign_group_rewards(task: Task, group: list[Episode], reward_model: RewardModel | None) -> None:
    """Outcome reward, shaped by the group-normalized reward-model score for open-ended tasks."""
    if task.open_ended and reward_model is not None:
        for episode in group:
            episode.rm_score = reward_model.score(episode.messages)
        for episode, score in zip(group, group_normalize([e.rm_score for e in group])):
            episode.reward = float(episode.outcome) * (0.5 + 0.5 * score)
    else:
        for episode in group:
            episode.reward = float(episode.outcome)


def make_optimizer(model, config: TrainConfig):
    optimizer = model.setup_optimizer(unembedding_lr=config.unembedding_lr, embedding_lr=config.embedding_lr,
                                      matrix_lr=config.matrix_lr, weight_decay=config.weight_decay)
    for group in optimizer.param_groups:
        group["lr"] = group["lr"] * config.init_lr_frac
        group["initial_lr"] = group["lr"]
    return optimizer


def eager_unless(compile_enabled: bool):
    """Run torch.compile-decorated code eagerly unless compilation was asked for."""
    import torch
    if compile_enabled:
        return contextlib.nullcontext()
    return torch.compiler.set_stance("force_eager")


def policy_gradient_update(model, optimizer, groups: list[list[Episode]], lr_mult: float, pad_token: int,
                           compile_enabled: bool = False) -> dict:
    import torch
    device = model.get_device()
    used = []
    for group in groups:
        rewards = torch.tensor([e.reward for e in group], dtype=torch.float)
        advantages = rewards - rewards.mean()
        if advantages.abs().max().item() < 1e-8:
            continue  # dynamic sampling: a group with one reward carries no signal
        used.append((group, advantages))
    stats = {"updated": False, "groups_used": len(used), "groups_skipped": len(groups) - len(used), "loss": 0.0, "tokens": 0}
    if not used:
        return stats
    batches = []
    total_valid = 0
    for group, advantages in used:
        length = max(len(e.ids) for e in group)
        ids = torch.tensor([e.ids + [pad_token] * (length - len(e.ids)) for e in group], dtype=torch.long, device=device)
        mask = torch.tensor([e.mask + [0] * (length - len(e.mask)) for e in group], dtype=torch.long, device=device)
        inputs, targets = ids[:, :-1], ids[:, 1:].clone()
        targets[mask[:, 1:] == 0] = -1
        total_valid += int((targets >= 0).sum())
        batches.append((inputs, targets, advantages.to(device)))
    model.train()
    loss_total = 0.0
    for inputs, targets, advantages in batches:
        logp = -model(inputs, targets, loss_reduction="none").view_as(inputs)
        loss = -(logp * advantages.unsqueeze(-1)).sum() / max(total_valid, 1)
        loss.backward()
        loss_total += loss.item()
    for group in optimizer.param_groups:
        group["lr"] = group["initial_lr"] * lr_mult
    with eager_unless(compile_enabled):
        optimizer.step()
    model.zero_grad(set_to_none=True)
    model.eval()
    stats.update(updated=True, loss=loss_total, tokens=total_valid)
    return stats


def episode_record(step: int | None, phase: str, episode: Episode) -> dict:
    return {"phase": phase, "step": step, "task": episode.task_id, "reward": episode.reward, "outcome": episode.outcome,
            "rm_score": episode.rm_score, "turns": episode.turns, "commands": episode.commands, "stop": episode.stop,
            "tokens": len(episode.ids), "generated_tokens": episode.generated_tokens, "messages": episode.messages}


def evaluate(env: Environment, tasks: list[Task], policy: Policy, samples: int, phase: str, log) -> dict:
    per_task, records, turns = {}, [], []
    for task in tasks:
        outcomes = []
        for _ in range(samples):
            episode = env.run_episode(task, policy)
            outcomes.append(float(episode.outcome))
            turns.append(episode.turns)
            records.append(episode_record(None, phase, episode))
        per_task[task.id] = sum(outcomes) / len(outcomes)
    pass_rate = sum(per_task.values()) / len(per_task) if per_task else 0.0
    log(f"eval {phase}: pass_rate={pass_rate:.3f} over {len(tasks)} tasks x {samples} samples")
    return {"pass_rate": pass_rate, "per_task": per_task, "mean_turns": sum(turns) / len(turns) if turns else 0.0,
            "episodes": len(records), "records": records}


def train(model, tokenizer, env: Environment, tasks: list[Task], config: TrainConfig,
          reward_model: RewardModel | None, seed: int, log) -> dict:
    from nanochat.engine import Engine
    engine = Engine(model, tokenizer)
    policy = ModelPolicy(engine, config.temperature, config.top_k, seed)
    optimizer = make_optimizer(model, config)
    pad_token = tokenizer.encode_special("<|assistant_end|>")
    rng = random.Random(seed)
    reward_curve, levels, records = [], [], []
    totals = {"episodes": 0, "updates": 0, "groups_skipped": 0, "turns": 0, "tokens": 0, "commands": 0,
              "stop_done": 0, "stop_turns": 0, "stop_tokens": 0, "sandbox_wall_s": 0.0, "sandbox_timeouts": 0}
    for step in range(config.steps):
        started = time.time()
        pool = curriculum_pool(tasks, step, config.steps, config.max_level)
        levels.append(unlocked_level(step, config.steps, config.max_level))
        chosen = rng.sample(pool, min(config.tasks_per_step, len(pool)))
        groups = []
        for task in chosen:
            group = [env.run_episode(task, policy) for _ in range(config.group_size)]
            assign_group_rewards(task, group, reward_model)
            groups.append(group)
            for episode in group:
                totals["episodes"] += 1
                totals["turns"] += episode.turns
                totals["tokens"] += len(episode.ids)
                totals["commands"] += episode.commands
                totals[f"stop_{episode.stop}"] += 1
                totals["sandbox_wall_s"] += episode.sandbox_wall_s
                totals["sandbox_timeouts"] += episode.timeouts
                records.append(episode_record(step, "train", episode))
        rewards = [e.reward for g in groups for e in g]
        mean_reward = sum(rewards) / len(rewards)
        reward_curve.append(mean_reward)
        update = policy_gradient_update(model, optimizer, groups, 1.0 - step / config.steps, pad_token, config.compile)
        totals["updates"] += int(update["updated"])
        totals["groups_skipped"] += update["groups_skipped"]
        control = progress(step + 1, config.steps, update["loss"], reward=mean_reward)
        act(control)  # no resume point: pause ends as stopped
        log(f"step {step}/{config.steps} level<={levels[-1]} tasks={[t.id for t in chosen]} reward={mean_reward:.3f} "
            f"loss={update['loss']:.5f} groups_used={update['groups_used']} wall={time.time() - started:.1f}s")
    n = max(totals["episodes"], 1)
    return {"steps": config.steps, "reward_curve": reward_curve, "curriculum_levels": levels, "episodes": totals["episodes"],
            "updates": totals["updates"], "groups_skipped": totals["groups_skipped"], "mean_turns": totals["turns"] / n,
            "mean_episode_tokens": totals["tokens"] / n, "commands": totals["commands"],
            "stops": {"done": totals["stop_done"], "turns": totals["stop_turns"], "tokens": totals["stop_tokens"]},
            "sandbox_wall_s": totals["sandbox_wall_s"], "sandbox_timeouts": totals["sandbox_timeouts"], "records": records}
