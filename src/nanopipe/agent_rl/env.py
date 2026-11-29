"""Multi-turn shell environment on top of the sandbox runner.

Protocol (plain text, so any chat-format model can play):
  user      : preamble + task prompt
  assistant : one command on a line starting with ``$ ``, or the word ``DONE``
  user      : ``exit <code>`` and the command's output (observation)
  ...       : until DONE, the turn budget or the token budget is reached
After the episode the task's ``check`` command runs in the same sandbox; exit 0 is the outcome.

Token accounting is done directly on token ids: sampled tokens are kept as sampled (mask 1),
observations are encoded and masked out (mask 0), so training is on exactly what the policy
produced, in the nanochat conversation format.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

from .sandbox import SandboxConfig, SandboxResult, open_sandbox
from .tasks import Task

PREAMBLE = ("You work in a sandboxed shell. Reply with exactly one command on a line starting with '$ '. "
            "After each command you see its exit code and output. Reply DONE when the task is complete.")
INVALID_OBS = "error: reply with '$ <command>' or DONE"
COMMAND_RE = re.compile(r"^\$ ?(.+?)\s*$")


class Policy(Protocol):
    def reset(self) -> None: ...
    def act(self, ids: list[int], max_new_tokens: int) -> tuple[list[int], list[int]]:
        """Return (generated token ids, mask) without the terminal token."""


@dataclass(frozen=True)
class Limits:
    max_turns: int = 4
    max_new_tokens: int = 64        # per turn
    max_episode_tokens: int = 1024  # whole conversation, prompt included
    max_obs_chars: int = 1200

    @classmethod
    def from_profile(cls, values: dict[str, str]) -> "Limits":
        return cls(max_turns=int(values.get("AGENT_RL_MAX_TURNS", "4")),
                   max_new_tokens=int(values.get("AGENT_RL_MAX_NEW_TOKENS", "64")),
                   max_episode_tokens=int(values.get("AGENT_RL_MAX_EPISODE_TOKENS", "1024")),
                   max_obs_chars=int(values.get("AGENT_RL_MAX_OBS_CHARS", "1200")))


@dataclass
class Episode:
    task_id: str
    ids: list[int]
    mask: list[int]
    messages: list[dict]
    turns: int
    commands: int
    outcome: bool
    stop: str                      # done | turns | tokens
    reward: float = 0.0
    rm_score: float | None = None
    sandbox_wall_s: float = 0.0
    timeouts: int = 0

    @property
    def generated_tokens(self) -> int:
        return sum(self.mask)


def parse_action(text: str) -> tuple[str, str | None]:
    for line in text.splitlines():
        line = line.strip()
        if line == "DONE":
            return "done", None
        match = COMMAND_RE.match(line)
        if match:
            return "command", match.group(1)
    return "invalid", None


def format_observation(result: SandboxResult, max_chars: int) -> str:
    head = f"exit {result.exit_code}" + (" (timeout)" if result.timed_out else "")
    body = result.stdout + result.stderr
    if len(body) > max_chars:
        body = body[:max_chars] + "\n...[truncated]"
    return head + ("\n" + body.rstrip("\n") if body.strip() else "")


class Environment:
    def __init__(self, tokenizer, sandbox: SandboxConfig, limits: Limits):
        self.tokenizer = tokenizer
        self.sandbox = sandbox
        self.limits = limits
        special = tokenizer.encode_special
        self.user_start, self.user_end = special("<|user_start|>"), special("<|user_end|>")
        self.assistant_start, self.assistant_end = special("<|assistant_start|>"), special("<|assistant_end|>")

    def first_message(self, task: Task) -> str:
        return f"{PREAMBLE}\n\nTask: {task.prompt}"

    def run_episode(self, task: Task, policy: Policy) -> Episode:
        limits = self.limits
        policy.reset()
        with open_sandbox(self.sandbox) as sandbox:
            for command in task.setup:
                result = sandbox.run(command)
                if not result.ok:
                    raise RuntimeError(f"task {task.id}: setup failed ({command!r}): {result.stderr.strip()}")
            messages = [{"role": "user", "content": self.first_message(task)}]
            ids, mask = self.tokenizer.render_conversation({"messages": messages})
            ids.append(self.assistant_start)
            mask.append(0)
            turns = commands = 0
            stop = "turns"
            for turn in range(limits.max_turns):
                budget = min(limits.max_new_tokens, limits.max_episode_tokens - len(ids) - 1)
                if budget <= 0:
                    stop = "tokens"
                    break
                generated, generated_mask = policy.act(ids, budget)
                text = self.tokenizer.decode(generated)
                ids.extend(generated)
                mask.extend(generated_mask)
                ids.append(self.assistant_end)
                mask.append(1)
                messages.append({"role": "assistant", "content": text})
                turns += 1
                kind, command = parse_action(text)
                if kind == "done":
                    stop = "done"
                    break
                if kind == "command":
                    commands += 1
                    observation = format_observation(sandbox.run(command), limits.max_obs_chars)
                else:
                    observation = INVALID_OBS
                if turn == limits.max_turns - 1:
                    break
                obs_ids = [self.user_start, *self.tokenizer.encode(observation), self.user_end, self.assistant_start]
                if len(ids) + len(obs_ids) + 1 >= limits.max_episode_tokens:
                    stop = "tokens"
                    break
                ids.extend(obs_ids)
                mask.extend([0] * len(obs_ids))
                messages.append({"role": "user", "content": observation})
            outcome = sandbox.run(task.check).ok
            return Episode(task_id=task.id, ids=ids, mask=mask, messages=messages, turns=turns, commands=commands,
                           outcome=outcome, stop=stop, reward=float(outcome),
                           sandbox_wall_s=sandbox.wall_s, timeouts=sandbox.timeouts)
