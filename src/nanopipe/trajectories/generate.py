"""Roll a policy out on sandboxed tasks, label each episode with the task verifier, build pairs and a card."""
from __future__ import annotations

import re
import zlib

SYSTEM_PROMPT = (
    "You are working in a shell sandbox with no network access. Solve the task step by step. "
    "Each turn, reply with exactly one shell command in a ```bash block. "
    "You will then see its exit code and output. When the task is complete, reply with the single word DONE."
)
NO_COMMAND = "No command found. Reply with one ```bash block, or with DONE when the task is complete."
_BLOCK = re.compile(r"```(?:bash|sh|shell|console)?[ \t]*\n(.*?)\n?```", re.DOTALL)
_NEED = re.compile(r"^[A-Za-z0-9._-]+$")
# Tools that need more than being on PATH get a functional probe.
PROBES = {"bashy-todo": "mkdir -p .probe && bashy todo --base-dir .probe list >/dev/null 2>&1"}


def extract_command(reply: str) -> str | None:
    match = _BLOCK.search(reply)
    command = match.group(1).strip() if match else ""
    return command or None


def is_done(reply: str) -> bool:
    return reply.strip().strip(".").upper() == "DONE"


def clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit] + f"\n[... {len(text) - limit} more characters]"


def observation(result, limit: int) -> str:
    lines = [f"exit_code: {result.exit_code}" + (" (timed out)" if result.timed_out else "")]
    if result.stdout.strip():
        lines.append("stdout:\n" + clip(result.stdout.rstrip(), limit))
    if result.stderr.strip():
        lines.append("stderr:\n" + clip(result.stderr.rstrip(), limit))
    return "\n".join(lines)


def episode_seed(seed: int, task_id: str, sample: int) -> int:
    """Stable per-episode seed; its parity follows the sample index."""
    return ((zlib.crc32(f"{seed}:{task_id}".encode()) >> 1 << 1) + sample) & 0x7FFFFFFF


def available_needs(tasks: list[dict], sandbox, timeout: float = 30.0) -> dict[str, bool]:
    """Probe once, inside the sandbox, for each tool the tasks say they need."""
    found = {}
    for need in sorted({need for task in tasks for need in task["needs"]}):
        if not _NEED.match(need):
            found[need] = False
            continue
        with sandbox.session() as session:
            found[need] = session.run(PROBES.get(need, f"command -v {need} >/dev/null 2>&1"), timeout).exit_code == 0
    return found


def run_episode(task: dict, policy, sandbox, *, policy_role: str = "teacher", sample: int = 0, seed: int = 0,
                max_turns: int = 6, cmd_timeout: float = 30.0, max_output: int = 2000) -> dict:
    """One multi-turn episode. Every command the policy issues runs in the sandbox session."""
    messages = [{"role": "user", "content": task["prompt"]}]
    steps, invalid, finished, error = [], 0, False, None
    verdict = None
    with sandbox.session() as session:
        if task["setup"]:
            setup = session.run(task["setup"], cmd_timeout)
            if setup.exit_code != 0:
                error = f"setup failed (exit {setup.exit_code})"
        if error is None:
            for _ in range(max_turns):
                reply = policy.complete([{"role": "system", "content": SYSTEM_PROMPT}, *messages], seed)
                messages.append({"role": "assistant", "content": reply})
                command = extract_command(reply)
                if command is None:
                    if is_done(reply):
                        finished = True
                        break
                    invalid += 1
                    messages.append({"role": "user", "content": NO_COMMAND})
                    continue
                result = session.run(command, cmd_timeout)
                steps.append({"command": command, "exit_code": result.exit_code, "timed_out": result.timed_out,
                              "stdout": clip(result.stdout, max_output), "stderr": clip(result.stderr, max_output)})
                messages.append({"role": "user", "content": observation(result, max_output)})
            verdict = session.run(task["verify"], cmd_timeout)
    return {
        "id": f'{task["id"]}#{policy_role}#{sample}', "task_id": task["id"], "domain": task["domain"],
        "split": task["split"], "prompt_sha256": task["prompt_sha256"], "policy": policy_role,
        "model": policy.name, "sample": sample, "seed": seed, "system": SYSTEM_PROMPT, "messages": messages,
        "steps": steps, "finished": finished, "invalid_turns": invalid, "error": error,
        "passed": bool(verdict is not None and verdict.exit_code == 0),
        "verify_exit_code": None if verdict is None else verdict.exit_code,
        "sandbox": sandbox.name,
    }


def count_tokens(tokenizer, trajectory: dict) -> int:
    """Length of the conversation as nanochat's chat template renders it for SFT."""
    conversation = {"messages": [{"role": "system", "content": trajectory["system"]}, *trajectory["messages"]]}
    ids, _ = tokenizer.render_conversation(conversation, max_tokens=10**9)
    return len(ids)


def sft_examples(trajectories: list[dict]) -> list[dict]:
    """Passing, cleanly finished episodes: alternating user/assistant messages, ready for chat SFT."""
    keep = ("id", "task_id", "domain", "policy", "model", "system", "messages", "n_tokens")
    return [{key: t[key] for key in keep if key in t} for t in trajectories
            if t["passed"] and t["finished"] and not t["error"] and not t["invalid_turns"]]


def _actions(trajectory: dict) -> list[str]:
    return [m["content"] for m in trajectory["messages"] if m["role"] == "assistant"]


def preference_pairs(trajectories: list[dict]) -> list[dict]:
    """Verifier-ranked pairs on the same task: a passing episode is preferred to a failing one.

    Episodes from several policies may be mixed (teacher now, student checkpoints later); `kind` says
    whether a pair compares one policy with itself or two different policies.
    """
    by_task = {}
    for t in trajectories:
        if not t["error"]:
            by_task.setdefault(t["task_id"], []).append(t)
    pairs = []
    for task_id, group in by_task.items():
        passed = [t for t in group if t["passed"]]
        failed = [t for t in group if not t["passed"]]
        if not passed:
            continue
        for i, rejected in enumerate(failed):
            chosen = passed[i % len(passed)]
            if _actions(chosen) == _actions(rejected):
                continue
            side = lambda t: {"trajectory_id": t["id"], "policy": t["policy"], "model": t["model"], "messages": t["messages"]}
            pairs.append({
                "id": f'{chosen["id"]}>{rejected["id"]}', "task_id": task_id, "domain": chosen["domain"],
                "kind": "pass_vs_fail" if chosen["policy"] == rejected["policy"] else f'{chosen["policy"]}_vs_{rejected["policy"]}',
                "label_source": "verifier", "system": chosen["system"], "prompt": chosen["messages"][0]["content"],
                "chosen": side(chosen), "rejected": side(rejected),
            })
    return pairs


def dataset_card(info: dict) -> str:
    teacher, sandbox, m = info["teacher"], info["sandbox"], info["metrics"]
    warning = ""
    if info["teacher_name"] == "fake" or sandbox["unsafe"]:
        warning = ("\n> **Test artefact.** Produced with the deterministic fake teacher and/or the unsafe local runner. "
                   "It checks the pipeline; it is not model-generated training data.\n")
    domains = "\n".join(f"| {d} | {c['episodes']} | {c['passed']} | {c['failed']} |" for d, c in sorted(info["domains"].items()))
    return f"""# nanopipe teacher trajectories ({info["profile"]} profile)
{warning}
Multi-turn shell trajectories for the nanopipe domain tasks (bash, Bash#, todo/sprint). A teacher model
acts one command per turn; every command runs in a sandbox; the task's verifier labels the episode pass or fail.

## Teacher

| Field | Value |
|---|---|
| Model | {teacher["model"]} |
| Version (revision) | {teacher["revision"]} |
| Licence | {teacher["licence"]} |
| Source | {teacher["source"]} |
| Served as | {teacher.get("served_model", "n/a")} (OpenAI-compatible endpoint, served locally: {teacher.get("local", "n/a")}) |
| Sampling | temperature {info["temperature"]}, max new tokens {info["max_new_tokens"]}, {info["samples"]} samples per task, seed {info["seed"]} |

Only open-weight teachers cleared in `THIRD_PARTY.md` section 3 are accepted. No output of a commercial model service is used.

## Sandbox

| Field | Value |
|---|---|
| Backend | {sandbox["backend"]}{" (UNSAFE: host execution, tests only)" if sandbox["unsafe"] else ""} |
| Image | {sandbox["image"] or "n/a"} |
| Network | {"none (checked: only the loopback interface exists)" if sandbox["network_isolated"] else "NOT isolated"} |
| Per command | fresh process, throwaway HOME, {info["cmd_timeout"]} s timeout, at most {info["max_turns"]} turns per episode |

## Tasks and splits

- Task manifest: `{info["tasks_file"]}` (sha256 `{info["tasks_sha256"]}`).
- Split used: **train only**. {m["tasks_heldout_excluded"]} task(s) were excluded because they are in a held-out split or match a held-out id or prompt hash. Output records were re-checked against the held-out set: {m["heldout_leaks"]} leak(s).
- {m["tasks_train"]} training task(s) selected, {m["tasks_skipped_missing_tool"]} skipped because the sandbox lacks a required tool.

| Domain | Episodes | Pass | Fail |
|---|---|---|---|
{domains}

## Files

| File | Rows | Content |
|---|---|---|
| `trajectories.jsonl` | {m["episodes"]} | every episode: messages, executed steps with exit codes and output, `passed` label, token count |
| `sft.jsonl` | {m["sft_examples"]} | passing episodes as alternating user/assistant `messages` (plus `system`), for chat SFT |
| `pairs.jsonl` | {m["pairs"]} | preference pairs on the same task, `chosen` (pass) over `rejected` (fail), `label_source: verifier` |
| `card.json` | 1 | this card as data |

Pair `kind` is `pass_vs_fail` when both sides come from one policy. Pairs against student checkpoints
(`teacher_vs_student`) are added by later stages with the same schema.

## Use and limits

- Intended for stage 06 (SFT), stage 07 (reward model) and stage 08 (DPO) of nanopipe.
- Labels come from task verifiers, which check outcomes, not style. A pass can still be a clumsy solution.
- Generated on {info["generated"]}. Dataset licence: the teacher's licence places no restriction on its outputs; the tasks and verifiers are authored in this repository (MIT).
"""
