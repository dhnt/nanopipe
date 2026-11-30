"""`nanopipe decide`: answer one typed question with the decider of a completed decide run.

The launcher (`nanopipe decide --profile P [--run DIR] [--json] < question.json`) saves stdin to a file and
calls `answer_file`. The question is one JSON object that `Decider.answer` accepts:

    {"type": "yesno" | "choice" | "score", "state": "...", "question": "...", "options": [...] | "levels": [...]}

or just {"workload": "<name>", "state": "..."} for a workload whose type, question and options or levels the
decider knows (nanopipe.decide.data.WORKLOADS). With `--json` stdout is exactly the answer as one JSON line,
{"type", "probabilities", "answer"} plus "value" for a score question; without it, a short text form.
Loading progress goes to stderr. Every refusal is a UsageError (exit 2).
"""
from __future__ import annotations

import contextlib
import json
import sys
from pathlib import Path

from ..core import UsageError, profile_values, stage_dir


def run_directory(profile: str, run_dir: str = "") -> Path:
    """The completed decide run to answer from: `run_dir`, or the profile's decide stage directory."""
    directory = Path(run_dir) if run_dir else stage_dir("decide", profile)
    if not (directory / "DONE").is_file() or not (directory / "decider" / "card.json").is_file():
        where = f"at {directory}" if run_dir else f"for profile {profile}"
        raise UsageError(f"decide: no completed decide run {where}; run `nanopipe run decide --profile {profile}` first")
    return directory


def parse_question(text: str) -> dict:
    """One question object; refuses text that is not a JSON object or has malformed options or levels."""
    try:
        question = json.loads(text)
    except ValueError as exc:
        raise UsageError(f"decide: the question on stdin is not valid JSON: {exc}") from None
    if not isinstance(question, dict):
        raise UsageError("decide: the question on stdin must be one JSON object")
    options = question.get("options")
    if options is not None and (not isinstance(options, list) or not all(isinstance(o, str) for o in options)):
        raise UsageError("decide: options must be a list of strings")
    levels = question.get("levels")
    if levels is not None and (not isinstance(levels, list) or not all(
            isinstance(level, dict) and isinstance(level.get("description"), str)
            and isinstance(level.get("value"), (int, float)) and not isinstance(level.get("value"), bool)
            for level in levels)):
        raise UsageError("decide: levels must be a list of objects with a numeric value and a text description")
    from .model import complete
    complete(question)  # type, state, question and at least two choices, before any model is loaded
    return question


def text_form(answer: dict) -> str:
    lines = [f"type: {answer['type']}", f"answer: {answer['answer']}"]
    if "value" in answer:
        lines.append(f"value: {answer['value']:.4f}")
    lines.append("probabilities: " + " ".join(f"{p:.4f}" for p in answer["probabilities"]))
    return "\n".join(lines)


def answer_file(profile: str, question_path: str, run_dir: str = "", as_json: bool = True) -> int:
    """Read the question file (and remove it), answer it and print the result."""
    path = Path(question_path)
    try:
        text = path.read_text(encoding="utf-8")
    finally:
        path.unlink(missing_ok=True)
    values = profile_values(profile)
    directory = run_directory(profile, run_dir)
    question = parse_question(text)
    from ..device import resolve_device
    from .model import load_decider
    # nanochat logs while loading; stdout carries the answer only.
    with contextlib.redirect_stdout(sys.stderr):
        decider = load_decider(directory, str(resolve_device(values["DEVICE"])), profile)
        answer = decider.answer(question)
    print(json.dumps(answer) if as_json else text_form(answer))
    return 0


__all__ = ["answer_file", "parse_question", "run_directory", "text_form"]
