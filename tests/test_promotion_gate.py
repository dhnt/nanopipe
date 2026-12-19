"""Local promotion criteria and checkpoint scoring, independent of the journal."""
import json

import pytest

from nanopipe import core, promotion_gate as gate


def test_windows():
    ids = list(range(31))
    mask = [i >= 12 and i != 17 for i in ids]
    windows = list(gate._windows(ids, mask, 5))
    assert all(len(inputs) == len(labels) <= 5 for inputs, labels in windows)
    assert [n for _, labels in windows for n in labels if n != -1] == [n for n in ids if mask[n]]
    assert all(y == -1 or y == x + 1 for inputs, labels in windows for x, y in zip(inputs, labels))


def test_regression_cannot_hide_in_average():
    champion = {name: (4.0, 42) for name in (*gate.SETS, "recent")}
    candidate = dict(champion, bash=(4.25, 42), recent=(1.0, 42))
    assert not gate._compare(champion, candidate, 0, 0)["passed"]
    assert gate._compare(champion, candidate, 0.25, 0)["passed"]
    candidate["recent"] = (4.01, 42)
    assert not gate._compare(champion, candidate, 0.25, 0)["passed"]
    for invalid in ((float("nan"), 42), (1, 0), (1, 12)):
        candidate["recent"] = invalid
        with pytest.raises(core.UsageError):
            gate._compare(champion, candidate, 0.25, 0)


def test_invalid_inputs(tmp_path):
    values = core.profile_values("tiny")
    for invalid in ("-0.1", "nan", "inf", "unknown"):
        with pytest.raises(core.UsageError):
            gate.evaluate("tiny", dict(values, INCR_FIXED_TOLERANCE=invalid), tmp_path, tmp_path, [])
    for rows in ([], [{"split": "train"}]):
        with pytest.raises(core.UsageError, match="held-out recent"):
            gate.evaluate("tiny", values, tmp_path, tmp_path, rows)


def test_checkpoint_comparison(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    core.fixture("tiny")
    values = core.profile_values("tiny")
    checkpoint = core.stage_dir("sft", "tiny")
    recent = [dict(split="heldout", messages=[dict(role="user", content="prompt " * 100),
                                             dict(role="assistant", content="answer " * 35)])]
    capsys.readouterr()
    result = gate.evaluate("tiny", values, checkpoint, checkpoint, recent)
    assert not capsys.readouterr().out
    assert result["passed"] and set(result["suites"]) == {*gate.SETS, "recent"}
    assert all(s["tokens"] > 0 and s["delta"] == 0 for s in result["suites"].values())
    json.dumps(result, allow_nan=False)
    with pytest.raises(core.UsageError):
        gate.evaluate("tiny", values, checkpoint, tmp_path / "missing", recent)
