"""P5 (04f8752c): metrics.json is always valid JSON, even when a stage records NaN as an empty marker."""
import json
import math
import subprocess

from nanopipe import core


def test_finite_json_replaces_non_finite_floats():
    value = {"a": float("nan"), "b": [1.0, float("inf"), {"c": -float("inf")}], "d": 2, "e": "nan", "f": (0.5,)}
    assert core.finite_json(value) == {"a": None, "b": [1.0, None, {"c": None}], "d": 2, "e": "nan", "f": [0.5]}


def test_stage_run_writes_null_not_nan(tmp_path, monkeypatch):
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    with core.stage_run("longctx", "tiny", 1, tmp_path, "cpu") as metrics:
        metrics.update({"train_loss_mean": float("nan"), "phases": [{"loss": float("nan"), "steps": 0}], "ok": 1.5})
    text = (core.stage_dir("longctx", "tiny") / "metrics.json").read_text()
    assert "NaN" not in text and "Infinity" not in text
    record = json.loads(text)
    assert record["metrics"]["train_loss_mean"] is None and record["metrics"]["phases"][0]["loss"] is None
    assert math.isclose(record["metrics"]["ok"], 1.5)
    # jq is what status, the UI bridge and the cloud runner read metrics.json with.
    out = subprocess.run(["jq", "-r", ".metrics.train_loss_mean", str(core.stage_dir("longctx", "tiny") / "metrics.json")],
                         capture_output=True, text=True)
    assert out.returncode == 0 and out.stdout.strip() == "null"
