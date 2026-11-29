"""Task table for the sandbox environment and the one-step to multi-step curriculum.

Tasks live in ``data/agent_rl/tasks.jsonl``. Each task has a prompt, optional setup commands
(run in the sandbox before the episode), an outcome ``check`` command (exit 0 means the task is
solved: a test or a store-state assertion), a difficulty level, and a reference ``solution`` used
by tests to prove every task is solvable inside the environment.

Levels:
  1  one shell command solves the task;
  2  two or more shell or Bash# steps, usually one depends on the output of another;
  3  bashy todo / sprint workflows (multi-step, need the bashy store inside the sandbox).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from ..source import ROOT

TASK_FILE = ROOT / "data" / "agent_rl" / "tasks.jsonl"
STORE = "bashy-store"  # requirement tag for tasks that use bashy todo / sprint


@dataclass(frozen=True)
class Task:
    id: str
    level: int
    kind: str
    prompt: str
    check: str
    setup: tuple[str, ...] = ()
    solution: tuple[str, ...] = ()
    requires: tuple[str, ...] = ()
    open_ended: bool = False

    @classmethod
    def from_json(cls, record: dict) -> "Task":
        return cls(id=record["id"], level=int(record["level"]), kind=record["kind"], prompt=record["prompt"],
                   check=record["check"], setup=tuple(record.get("setup", ())), solution=tuple(record.get("solution", ())),
                   requires=tuple(record.get("requires", ())), open_ended=bool(record.get("open_ended", False)))


def load_tasks(path: Path = TASK_FILE) -> list[Task]:
    tasks = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            tasks.append(Task.from_json(json.loads(line)))
    ids = [t.id for t in tasks]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate task ids in " + str(path))
    for task in tasks:
        if task.level not in (1, 2, 3) or task.kind not in ("shell", "bashsharp", "todo", "sprint"):
            raise ValueError(f"task {task.id}: bad level or kind")
    return tasks


def available_tasks(tasks: list[Task], max_level: int, store_available: bool) -> tuple[list[Task], list[Task]]:
    """Split tasks into (usable, unavailable) for this run."""
    usable, unavailable = [], []
    for task in tasks:
        if task.level > max_level:
            continue
        if STORE in task.requires and not store_available:
            unavailable.append(task)
        else:
            usable.append(task)
    return usable, unavailable


def unlocked_level(step: int, num_steps: int, max_level: int) -> int:
    """Curriculum: levels unlock evenly over the run, starting with one-step tasks.

    With max_level 3 and 9 steps: steps 0-2 draw from level 1, 3-5 from levels 1-2, 6-8 from all.
    """
    if num_steps <= 0 or max_level <= 1:
        return max_level
    return min(max_level, 1 + (step * max_level) // num_steps)


def curriculum_pool(tasks: list[Task], step: int, num_steps: int, max_level: int) -> list[Task]:
    level = unlocked_level(step, num_steps, max_level)
    pool = [t for t in tasks if t.level <= level]
    return pool or list(tasks)
