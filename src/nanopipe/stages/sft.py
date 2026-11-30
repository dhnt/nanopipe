"""Stage 06 supervised fine-tuning on chat and tool-use conversations.

The training shape follows nanochat's ``scripts/chat_sft.py`` at the repository
pin recorded in ``THIRD_PARTY.md``: conversations use nanochat's renderer,
only assistant/tool-call tokens contribute to the loss, and every packed row is
aligned at BOS. The stage is deliberately single-process so the tiny CPU fixture
and the one-GPU smoke profile exercise the same code.
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
from pathlib import Path
from typing import Any, Iterable, Protocol

import torch

from nanopipe.core import (
    ROOT,
    UsageError,
    act,
    controlled,
    load_checkpoint,
    profile_values,
    progress,
    save_checkpoint,
    stage_dir,
    stage_run,
)
from nanopipe.device import resolve_device


def _expand_path(value: str, profile: str) -> Path:
    return Path(value.format(home=str(Path(os.environ.get("NANOPIPE_HOME", "./.nanopipe"))), profile=profile,
                             repo=str(ROOT)))


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise UsageError(f"invalid JSONL at {path}:{line_number}: {exc.msg}") from exc
            if not isinstance(row, dict):
                raise UsageError(f"invalid JSONL object at {path}:{line_number}")
            rows.append(row)
    return rows


def _tool_text(call: dict[str, Any]) -> str:
    function = call.get("function", call)
    name = str(function.get("name", call.get("name", "tool")))
    arguments = function.get("arguments", call.get("arguments", {}))
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError:
            pass
    return json.dumps({"name": name, "arguments": arguments}, sort_keys=True, separators=(",", ":"))


def normalize_conversation(row: dict[str, Any]) -> dict[str, Any]:
    """Convert nanochat or OpenAI-style tool messages to nanochat's template.

    Nanochat represents a tool exchange as parts of one assistant turn. Tool
    calls are supervised and tool outputs are masked by ``render_conversation``.
    """
    raw_messages = row.get("messages")
    if not isinstance(raw_messages, list) or not raw_messages:
        raise UsageError("SFT row must contain a non-empty messages list")
    messages: list[dict[str, Any]] = []
    pending_assistant: list[dict[str, str]] | None = None
    for raw in raw_messages:
        if not isinstance(raw, dict) or raw.get("role") not in {"system", "user", "assistant", "tool"}:
            raise UsageError("SFT messages must use system, user, assistant, or tool roles")
        role = raw["role"]
        if role == "tool":
            if pending_assistant is None:
                raise UsageError("tool output must follow an assistant tool call")
            pending_assistant.append({"type": "python_output", "text": str(raw.get("content", ""))})
            continue
        if role == "assistant":
            content = raw.get("content", "")
            calls = raw.get("tool_calls", [])
            if calls:
                parts: list[dict[str, str]] = []
                if content:
                    parts.append({"type": "text", "text": str(content)})
                parts.extend({"type": "python", "text": _tool_text(call)} for call in calls)
                messages.append({"role": "assistant", "content": parts})
                pending_assistant = parts
                continue
            if pending_assistant is not None and messages and messages[-1]["role"] == "assistant":
                if content:
                    pending_assistant.append({"type": "text", "text": str(content)})
                pending_assistant = None
                continue
            if not isinstance(content, (str, list)):
                raise UsageError("assistant content must be text or nanochat tool parts")
            messages.append({"role": role, "content": content})
            pending_assistant = content if isinstance(content, list) else None
            continue
        pending_assistant = None
        messages.append({"role": role, "content": str(raw.get("content", ""))})
    # Teacher generators may leave metadata around the conversation; nanochat
    # consumes only messages. A system turn is merged into the first user turn by
    # its renderer.
    return {"messages": messages}


def _load_training_rows(profile: str, values: dict[str, str]) -> tuple[list[dict[str, Any]], int, int, str]:
    selected = os.environ.get("NANOPIPE_SELECTED_STAGES", "")
    trajectories_selected = not selected or ",trajectories," in selected
    if profile == "tiny":
        general_path = ROOT / "data/sft/tiny_general.jsonl"
        trajectory_path = (stage_dir("trajectories", profile) / "sft.jsonl") if selected else ROOT / "data/sft/tiny_trajectories.jsonl"
    else:
        general_value = values.get("SFT_GENERAL_DATA")
        trajectory_value = values.get("SFT_TRAJECTORIES")
        if not general_value:
            raise UsageError(f"profile {profile} requires SFT_GENERAL_DATA")
        general_path = _expand_path(general_value, profile)
        trajectory_path = _expand_path(trajectory_value, profile) if trajectory_value else stage_dir("trajectories", profile) / "sft.jsonl"
    if not general_path.is_file():
        raise UsageError(f"sft: missing general instruction mix: {general_path}")
    general = _read_jsonl(general_path)
    reason = ""
    if not trajectories_selected:
        trajectory_rows = []
        reason = "trajectories stage not selected"
    elif not trajectory_path.is_file():
        trajectory_rows = []
        reason = "trajectories output missing"
    else:
        trajectory_rows = _read_jsonl(trajectory_path)
    # Failed attempts belong in preference/RL data, not the cold-start target.
    successful = [row for row in trajectory_rows if row.get("passed", row.get("pass", True)) is True]
    if not successful and not reason:
        reason = "no passing trajectories"
    rows = [normalize_conversation(row) for row in [*general, *successful]]
    return rows, len(general), len(successful), reason


def _render_rows(tokenizer: Any, rows: Iterable[dict[str, Any]], sequence_len: int) -> list[tuple[list[int], list[int]]]:
    rendered: list[tuple[list[int], list[int]]] = []
    for conversation in rows:
        ids, mask = tokenizer.render_conversation(conversation, max_tokens=sequence_len + 1)
        if len(ids) >= 2 and any(mask[1:]):
            rendered.append((ids, mask))
    if not rendered:
        raise UsageError("sft: no assistant target tokens remain after rendering")
    return rendered


def _batch(
    rendered: list[tuple[list[int], list[int]]],
    indices: list[int],
    sequence_len: int,
    bos: int,
    device: torch.device,
) -> tuple[torch.Tensor, torch.Tensor, int]:
    rows: list[list[int]] = []
    masks: list[list[int]] = []
    supervised = 0
    capacity = sequence_len + 1
    for index in indices:
        ids, mask = rendered[index]
        padding = capacity - len(ids)
        rows.append(ids + [bos] * padding)
        masks.append(mask + [0] * padding)
        supervised += sum(mask[1:])
    tokens = torch.tensor(rows, dtype=torch.long, device=device)
    targets = tokens[:, 1:].clone()
    target_mask = torch.tensor(masks, dtype=torch.bool, device=device)[:, 1:]
    targets[~target_mask] = -1
    return tokens[:, :-1].contiguous(), targets.contiguous(), supervised


def _domain_cases(profile: str, values: dict[str, str]) -> list[dict[str, Any]]:
    if profile == "tiny":
        path = ROOT / "data/sft/tiny_domain_eval.jsonl"
    else:
        value = values.get("SFT_DOMAIN_EVAL")
        if not value:
            raise UsageError(f"profile {profile} requires SFT_DOMAIN_EVAL from S2")
        path = _expand_path(value, profile)
    if not path.is_file():
        raise UsageError(f"sft: missing S2 domain eval input: {path}")
    cases = _read_jsonl(path)
    if not cases:
        raise UsageError("sft: S2 domain eval input is empty")
    return cases


def _passes(case: dict[str, Any], answer: str) -> bool:
    expected = str(case.get("expected", "")).strip()
    actual = answer.strip()
    verifier = case.get("verifier", "exact")
    if verifier == "contains":
        return expected in actual
    if verifier == "exact":
        return actual == expected
    raise UsageError(f"unsupported S2 verifier in SFT adapter: {verifier}")


@torch.inference_mode()
def domain_pass_rate(model: Any, tokenizer: Any, cases: list[dict[str, Any]], seed: int, max_new_tokens: int) -> float:
    model.eval()
    assistant_end = tokenizer.encode_special("<|assistant_end|>")
    passed = 0
    for case in cases:
        conversation = normalize_conversation(case)
        messages = conversation["messages"]
        if messages[-1]["role"] != "assistant":
            messages.append({"role": "assistant", "content": ""})
        prompt = tokenizer.render_for_completion(conversation)
        generated: list[int] = []
        for token in model.generate(prompt, max_tokens=max_new_tokens, temperature=0, seed=seed):
            if token == assistant_end:
                break
            generated.append(token)
        passed += int(_passes(case, tokenizer.decode(generated)))
    return passed / len(cases)


class TrainingExtension(Protocol):
    """An optional addition to the SFT step, used by another implementation of this stage.

    ``begin`` runs inside the stage run after the model is loaded and before the domain eval;
    ``after_backward`` runs every step after the CE loss's backward pass and before gradient clipping,
    so it may add its own gradients; ``finish`` adds metrics. Without an extension, ``_train`` is the
    default SFT and writes exactly the default metrics.
    """

    def begin(self, model: Any, tokenizer: Any, sequence_len: int, batch_size: int, device: Any) -> None: ...

    def after_backward(self, step: int) -> None: ...

    def finish(self, metrics: dict[str, Any], losses: list[float], ce_seconds: list[float]) -> None: ...


def _sync(device: Any) -> None:
    if getattr(device, "type", str(device)) == "cuda":
        torch.cuda.synchronize()


def _train(profile: str, seed: int, extension: TrainingExtension | None = None) -> None:
    values = profile_values(profile)
    input_path = stage_dir("longctx", profile)
    # A fixture may have left a placeholder DONE for this stage. Clear it before
    # any fallible work so DONE continues to mean the real SFT run succeeded.
    (stage_dir("sft", profile) / "DONE").unlink(missing_ok=True)
    if not (input_path / "DONE").is_file():
        raise UsageError(f"sft: missing input DONE: {input_path / 'DONE'}")
    torch.manual_seed(seed)
    device = resolve_device(values["DEVICE"])
    with stage_run("sft", profile, seed, input_path, str(device)) as metrics:
        model, tokenizer, meta = load_checkpoint("longctx", profile, device)
        model.train()
        rows, general_count, trajectory_count, trajectory_reason = _load_training_rows(profile, values)
        sequence_len = min(int(values.get("SFT_SEQ_LEN", values["SEQ_LEN"])), model.config.sequence_len)
        rendered = _render_rows(tokenizer, rows, sequence_len)
        batch_size = int(values.get("SFT_BATCH_SIZE", values["BATCH_SIZE"]))
        configured_epochs = float(values.get("SFT_EPOCHS", "1"))
        max_steps = int(values.get("SFT_STEPS", values["STEPS"]))
        learning_rate = float(values.get("SFT_LEARNING_RATE", "0.001"))
        max_new_tokens = int(values.get("SFT_EVAL_MAX_NEW_TOKENS", "16"))
        if batch_size < 1 or configured_epochs <= 0 or max_steps < 1:
            raise UsageError("SFT batch size, epochs, and steps must be positive")
        total_examples = max(1, math.ceil(len(rendered) * configured_epochs))
        total_steps = min(max_steps, math.ceil(total_examples / batch_size))
        cases = _domain_cases(profile, values)
        if extension is not None:
            extension.begin(model, tokenizer, sequence_len, batch_size, device)
        before_rate = domain_pass_rate(model, tokenizer, cases, seed, max_new_tokens)
        # AdamW keeps the tiny CPU path quick. The same assistant-only targets and
        # schedule shape as nanochat chat_sft are retained; the full nanochat Muon
        # optimizer remains the earlier stages' responsibility.
        optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=0.0)
        losses: list[float] = []
        ce_seconds: list[float] = []
        supervised_tokens = 0
        examples_seen = 0
        bos = tokenizer.get_bos_token_id()
        for step in range(total_steps):
            start = step * batch_size
            indices = [(start + offset) % len(rendered) for offset in range(min(batch_size, total_examples - start))]
            inputs, targets, target_count = _batch(rendered, indices, sequence_len, bos, device)
            optimizer.zero_grad(set_to_none=True)
            started = time.perf_counter()
            loss = model(inputs, targets)
            loss.backward()
            if extension is not None:
                _sync(device)
                ce_seconds.append(time.perf_counter() - started)
                extension.after_backward(step)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            losses.append(float(loss.detach()))
            supervised_tokens += target_count
            examples_seen += len(indices)
            control = progress(step + 1, total_steps, losses[-1],
                               jepa_loss=extension.losses[-1] if getattr(extension, "losses", None) else None)
            act(control)  # no resume point: pause ends as stopped
        after_rate = domain_pass_rate(model, tokenizer, cases, seed, max_new_tokens)
        meta = dict(meta)
        meta.update({
            "stage": "sft",
            "sft_steps": total_steps,
            "sft_epochs": examples_seen / len(rendered),
            "sft_examples": len(rendered),
        })
        save_checkpoint("sft", profile, model, meta)
        metrics.update({
            "train_loss_initial": losses[0],
            "train_loss_final": losses[-1],
            "train_loss_min": min(losses),
            "steps": total_steps,
            "epochs_configured": configured_epochs,
            "epochs_completed": examples_seen / len(rendered),
            "examples_general": general_count,
            "examples_trajectories": trajectory_count,
            "supervised_tokens": supervised_tokens,
            "s2_domain_cases": len(cases),
            "s2_domain_pass_rate_stage05": before_rate,
            "s2_domain_pass_rate_sft": after_rate,
        })
        if extension is not None:
            extension.finish(metrics, losses, ce_seconds)
        if trajectory_reason:
            (stage_dir("sft", profile) / "log.txt").write_text(
                f"sft completed; trajectories: {trajectory_reason}\n", encoding="utf-8"
            )


@controlled
def run_sft(profile: str, seed: int | None = None) -> int:
    try:
        values = profile_values(profile)
        _train(profile, int(values["SEED"]) if seed is None else int(seed))
        return 0
    except (UsageError, AssertionError, ValueError, RuntimeError, FileNotFoundError, ImportError, OSError) as exc:
        __import__("nanopipe.core", fromlist=["report_error"]).report_error(exc)
        return 2
