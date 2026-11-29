"""Offline benchmark plumbing, scoring, revision pinning and sandbox boundaries."""
from pathlib import Path

import pytest

from nanopipe.eval import general
from nanopipe.trajectories.sandbox import SandboxError

UNSAFE_TEST = {"EVAL_CODE_BACKEND": "local", "EVAL_UNSAFE_LOCAL_TEST": "1"}


@pytest.mark.parametrize("suite", ["humaneval", "mbpp"])
def test_code_scores_reference_and_wrong_in_runner(suite):
    rows = general._rows(suite, "tiny", 2)
    answers = iter(row["solution"] for row in rows)
    run = getattr(general, "run_" + suite)
    assert run(lambda _: next(answers), 2, values=UNSAFE_TEST) == (1.0, 2)
    assert run(lambda _: "raise AssertionError('wrong')", 2, values=UNSAFE_TEST) == (0.0, 2)


def test_gsm_answer_and_limit():
    assert general.run_gsm8k(lambda _: "Work\n#### 5", 2) == (1.0, 2)
    assert general.run_gsm8k(lambda _: "no numeric answer", 2) == (0.0, 2)
    assert general._number("#### 1,234.00") == 1234
    assert len(general._rows("gsm8k", "tiny", 0)) == 3
    with pytest.raises(ValueError, match="non-negative"):
        general._rows("gsm8k", "tiny", -1)


@pytest.mark.parametrize("profile,values", [("tiny", {"EVAL_CODE_BACKEND": "local"}),
                                           ("pass1", UNSAFE_TEST), ("tiny", {})])
def test_unsafe_or_missing_sandbox_never_generates(profile, values):
    def forbidden(_):
        pytest.fail("generated without an available safe runner")
    with pytest.raises(SandboxError):
        general.run_humaneval(forbidden, 2, profile=profile, values=values)


def test_tiny_does_not_download(monkeypatch):
    monkeypatch.setattr(general, "_hub_rows", lambda _: pytest.fail("tiny downloaded"))
    for suite in general.GENERAL:
        assert len(general._rows(suite, "tiny", 2)) == 2


def test_pinned_cache_and_offline_read(tmp_path, monkeypatch):
    import huggingface_hub
    import pyarrow as pa
    import pyarrow.parquet as pq
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path / "np"))
    snapshot = tmp_path / "snapshot"
    (snapshot / "main").mkdir(parents=True)
    pq.write_table(pa.Table.from_pylist([{"question": "q", "answer": "#### 4"}]),
                   snapshot / "main/test-00000.parquet")
    calls = []
    def download(**kwargs):
        calls.append(kwargs)
        assert kwargs["repo_id"] == "openai/gsm8k"
        assert kwargs["revision"] == "740312add88f"
        assert Path(kwargs["cache_dir"]).is_relative_to(tmp_path / "np")
        assert kwargs["allow_patterns"] == ["main/test-*.parquet"]
        return str(snapshot)
    monkeypatch.setattr(huggingface_hub, "snapshot_download", download)
    assert general._rows("gsm8k", "pass1", 1) == [{"question": "q", "answer": "#### 4"}]
    assert len(calls) == 1 and calls[0]["local_files_only"]


def test_unavailable_data_is_not_zero(monkeypatch):
    def offline(_):
        raise OSError("not cached; no network")
    monkeypatch.setattr(general, "_hub_rows", offline)
    with pytest.raises(OSError, match="not cached"):
        general.run_gsm8k(lambda _: "4", 2, profile="pass1")


def test_core_uses_nanochat_and_counts_items(monkeypatch):
    from nanopipe import core
    core.ensure_source()
    import nanochat.core_eval
    def evaluate(model, tokenizer, rows, device, meta):
        assert len(rows) == 2 and meta["num_fewshot"] == 0
        assert meta["task_type"] == "multiple_choice"
        return 0.5
    monkeypatch.setattr(nanochat.core_eval, "evaluate_task", evaluate)
    assert general.run_core(None, None, "cpu", 2) == (0.5, 2)


def test_missing_data_recorded_as_skip(tmp_path, monkeypatch):
    from nanopipe.stages import eval as stage
    from nanopipe.eval import tasks
    class Model:
        def eval(self): pass
        def parameters(self): return []
    monkeypatch.setattr(stage, "_checkpoint_dir", lambda p: p)
    monkeypatch.setattr(stage, "_load", lambda *a: (Model(), None, None))
    monkeypatch.setattr(stage, "Generator", lambda *a: lambda _: "")
    manifest = tasks.verify_manifest()
    monkeypatch.setattr(tasks, "verify_manifest", lambda: manifest)
    monkeypatch.setattr(tasks, "load_set", lambda *a: [])
    def unavailable(*a, **kw):
        raise OSError("data not cached; no network")
    monkeypatch.setattr(general, "run_gsm8k", unavailable)
    metrics = {}
    stage.evaluate(tmp_path, "tiny", {"EVAL_GENERAL": "gsm8k"}, "cpu", metrics)
    assert metrics["gsm8k_n"] == 0 and metrics["gsm8k_score"] is None
    assert metrics["skipped"]["gsm8k"] == "OSError: data not cached; no network"


def test_humaneval_keeps_prompt_imports(monkeypatch):
    row = {"prompt": 'from math import sqrt\ndef root(x):\n    """Return its square root."""\n',
           "entry_point": "root", "test": "def check(f):\n    assert f(9) == 3\n"}
    monkeypatch.setattr(general, "_rows", lambda *a: [row])
    for answer in ("def root(x):\n    return sqrt(x)\n", "    return sqrt(x)\n"):
        assert general.run_humaneval(lambda _: answer, 1, values=UNSAFE_TEST) == (1.0, 1)
