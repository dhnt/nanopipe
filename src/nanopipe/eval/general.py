"""Pinned eval-only benchmarks; tiny uses authored offline plumbing samples.

CORE is zero-shot item-weighted accuracy on the R0 MMLU/ARC subset, using
nanochat.core_eval, not the full DCLM centered score. No unreviewed eval bundle.
"""
from __future__ import annotations

import json
import re
import shlex
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .. import core
from ..offline import require_online
from ..trajectories.sandbox import SandboxError, make_sandbox
from .judges import extract_code

GENERAL = ("core", "gsm8k", "humaneval", "mbpp")
# THIRD_PARTY.md R0 clearance: repo, immutable revision, config, test split.
DATASETS = {
    "mmlu": ("cais/mmlu", "c30699e8356d", "all"),
    "arc_easy": ("allenai/ai2_arc", "210d026faf99", "ARC-Easy"),
    "arc_challenge": ("allenai/ai2_arc", "210d026faf99", "ARC-Challenge"),
    "gsm8k": ("openai/gsm8k", "740312add88f", "main"),
    "humaneval": ("openai/openai_humaneval", "7dce6050a7d6", "openai_humaneval"),
    "mbpp": ("google-research-datasets/mbpp", "4bb6404fdc6c", "full"),
}
SAMPLES = Path(__file__).with_name("samples.json")


def _hub_rows(name):
    """Use only files at the cleared revision, including when offline.

    A completed snapshot is discoverable without a network request. Hub storage
    and metadata live under NANOPIPE_HOME, never the user's default HF cache.
    """
    from huggingface_hub import snapshot_download
    import pyarrow.parquet as pq
    repo, revision, config = DATASETS[name]
    cache = core.home() / "eval" / "hub"
    kwargs = dict(repo_id=repo, repo_type="dataset", revision=revision,
                  cache_dir=str(cache), allow_patterns=[f"{config}/test-*.parquet"])
    try:
        snapshot = Path(snapshot_download(**kwargs, local_files_only=True))
        paths = sorted(snapshot.glob(f"{config}/test-*.parquet"))
        if not paths:
            raise FileNotFoundError("test shards not cached")
    except (OSError, ValueError):
        require_online(f"Hub evaluation dataset {repo}/{config}")
        snapshot = Path(snapshot_download(**kwargs))
        paths = sorted(snapshot.glob(f"{config}/test-*.parquet"))
    if not paths:
        raise FileNotFoundError(f"{name}: no test shards at cleared revision {revision}")
    for path in paths:
        for batch in pq.ParquetFile(path).iter_batches(batch_size=64):
            yield from batch.to_pylist()


def _rows(suite, profile, limit):
    if limit < 0:
        raise ValueError("EVAL_GENERAL_LIMIT must be non-negative")
    if profile == "tiny":
        rows = json.loads(SAMPLES.read_text(encoding="utf-8"))[suite]
        return rows[:limit] if limit else rows
    from itertools import islice
    if suite == "core":
        def constituents():
            # Round-robin keeps a bounded run representative of the cleared subset.
            from itertools import zip_longest
            streams = [_hub_rows(n) for n in ("mmlu", "arc_easy", "arc_challenge")]
            for group in zip_longest(*streams):
                for i, row in enumerate(group):
                    if row is None:
                        continue
                    if i == 0:
                        yield {"query": row["question"], "choices": row["choices"], "gold": int(row["answer"])}
                    else:
                        choices = row["choices"]
                        yield {"query": row["question"], "choices": choices["text"],
                               "gold": choices["label"].index(row["answerKey"])}
        stream = constituents()
    else:
        stream = _hub_rows(suite)
    rows = list(islice(stream, limit)) if limit else list(stream)
    if not rows:
        raise ValueError(f"{suite}: empty test set")
    return rows


def run_core(model, tokenizer, device, limit, *, profile="tiny", values=None):
    from nanochat.core_eval import evaluate_task
    rows = _rows("core", profile, limit)
    score = evaluate_task(model, tokenizer, rows, device, {
        "task_type": "multiple_choice", "num_fewshot": 0, "continuation_delimiter": " "})
    return float(score), len(rows)


def _number(text):
    # GSM8K's final answer follows ####; accept a model's last numeric answer too.
    numbers = re.findall(r"[-+]?\d[\d,]*(?:\.\d+)?", text.rsplit("####", 1)[-1])
    try:
        return Decimal(numbers[-1].replace(",", "")) if numbers else None
    except InvalidOperation:
        return None


def run_gsm8k(generate, limit, *, profile="tiny", values=None):
    rows = _rows("gsm8k", profile, limit)
    correct = 0
    for row in rows:
        answer = _number(generate(row["question"] + "\nGive the final answer after ####."))
        correct += answer is not None and answer == _number(row["answer"])
    return correct / len(rows), len(rows)


def _sandbox(profile, values):
    values = values or {}
    backend = values.get("EVAL_CODE_BACKEND", "oci")
    if backend == "local" and (profile != "tiny" or values.get("EVAL_UNSAFE_LOCAL_TEST") != "1"):
        raise SandboxError("UNSAFE local backend requires tiny and EVAL_UNSAFE_LOCAL_TEST=1")
    if backend == "oci" and not values.get("EVAL_OCI_IMAGE"):
        raise SandboxError("EVAL_OCI_IMAGE is required for the oci sandbox")
    sandbox = make_sandbox(backend, values.get("EVAL_OCI_IMAGE", ""))
    sandbox.check()
    # Missing python is infrastructure failure, never a model score of zero.
    with sandbox.session() as session:
        result = session.run("python3 -I -c 'print(1)'", 10)
    if result.exit_code or result.stdout.strip() != "1":
        raise SandboxError("code sandbox Python preflight failed")
    return sandbox


def _run_code(suite, generate, limit, profile, values):
    sandbox = _sandbox(profile, values)
    rows = _rows(suite, profile, limit)
    correct = 0
    for row in rows:
        if suite == "humaneval":
            prompt = row["prompt"] + "\nReturn the complete Python function in a code fence."
            program = extract_code(generate(prompt))
            # HumanEval prompts carry imports and the function signature. Full
            # fenced programs and raw indented continuations are both supported.
            if not re.search(r"\bdef\s+" + re.escape(row["entry_point"]) + r"\s*\(", program):
                program = generate_continuation(program)
            # Keep imports and helpers supplied by the benchmark prompt. A full
            # definition replaces its stub; a continuation fills the stub body.
            program = row["prompt"] + "\n" + program
            program += "\n" + row["test"] + f"\ncheck({row['entry_point']})\n"
        else:
            prompt = row["text"] + "\nReturn Python code passing:\n" + "\n".join(row["test_list"])
            program = (row.get("test_setup_code") or "") + "\n" + extract_code(generate(prompt))
            program += "\n" + "\n".join(row["test_list"]) + "\n"
        with sandbox.session() as session:
            # Quote source as data; it is interpreted only by Python in the runner.
            result = session.run("python3 -I -c " + shlex.quote(program), 10)
        if result.exit_code in (125, 126, 127):
            raise SandboxError(f"code sandbox unavailable (exit {result.exit_code})")
        correct += result.exit_code == 0 and not result.timed_out
    return correct / len(rows), len(rows)


def generate_continuation(program):
    # extract_code strips the first line's indentation; restore a function body.
    return "\n".join("    " + line if not line.startswith(" ") else line for line in program.splitlines()) + "\n"


def run_humaneval(generate, limit, *, profile="tiny", values=None):
    return _run_code("humaneval", generate, limit, profile, values)


def run_mbpp(generate, limit, *, profile="tiny", values=None):
    return _run_code("mbpp", generate, limit, profile, values)
