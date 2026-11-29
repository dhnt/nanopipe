"""General benchmarks: CORE, GSM8K, HumanEval, MBPP. Each returns (score, n) or raises.

nanochat is imported, not copied. Data comes from nanochat's own cached downloader, so
these suites are skipped (with a recorded reason) when the data is not cached and there is no network.
"""
from __future__ import annotations

import sys

from ..source import SOURCE

GENERAL = ("core", "gsm8k", "humaneval", "mbpp")


def _nanochat_path():
    if str(SOURCE) not in sys.path:
        sys.path.insert(0, str(SOURCE))


def run_core(model, tokenizer, device, limit):
    _nanochat_path()
    from scripts.base_eval import evaluate_core
    out = evaluate_core(model, tokenizer, device, max_per_task=limit or -1)
    return float(out["core_metric"]), len(out["results"])


def _score_generative(task, generate, limit, evaluate=None):
    n = min(len(task), limit) if limit else len(task)
    correct = 0
    for i in range(n):
        conversation = task[i]
        prompt = conversation["messages"][0]["content"]
        correct += int(bool((evaluate or task.evaluate)(conversation, generate(prompt))))
    return correct / max(n, 1), n


def run_gsm8k(generate, limit):
    _nanochat_path()
    from tasks.gsm8k import GSM8K
    return _score_generative(GSM8K("main", "test"), generate, limit)


def run_humaneval(generate, limit):
    _nanochat_path()
    from tasks.humaneval import HumanEval
    return _score_generative(HumanEval(), generate, limit)


class MBPP:
    """MBPP (sanitized-free 'full' test split) with nanochat's fence extractor and sandbox."""

    def __init__(self):
        _nanochat_path()
        from tasks.common import load_hub_dataset
        self.ds = load_hub_dataset("google-research-datasets/mbpp", "full", split="test")

    def __len__(self):
        return len(self.ds)

    def __getitem__(self, index):
        row = self.ds[index]
        tests = "\n".join(row["test_list"])
        prompt = f"{row['text']}\nYour code should pass these tests:\n{tests}"
        return {"messages": [{"role": "user", "content": prompt}], "setup": row.get("test_setup_code") or "", "tests": tests}

    def evaluate(self, conversation, completion):
        from nanochat.execution import execute_code
        from tasks.humaneval import extract_program
        program = f"{conversation['setup']}\n{extract_program(completion)}\n\n{conversation['tests']}\n"
        return execute_code(program).success


def run_mbpp(generate, limit):
    task = MBPP()
    return _score_generative(task, generate, limit)
