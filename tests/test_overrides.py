"""Environment overrides reach stage code through the Bash# fence (bashy 751/44c5f51f workaround)."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from nanopipe.core import profile_values

ROOT = Path(__file__).resolve().parents[1]


def test_env_overrides_profile_keys_and_stage_prefixes(monkeypatch):
    monkeypatch.setenv("SEED", "7")
    monkeypatch.setenv("RM_JUDGE_MODEL", "some-model")
    monkeypatch.setenv("UNRELATED_KEY", "x")
    values = profile_values("tiny")
    assert values["SEED"] == "7"
    assert values["RM_JUDGE_MODEL"] == "some-model"
    assert "UNRELATED_KEY" not in values


@pytest.mark.skipif(shutil.which("bashy") is None, reason="bashy is required to run stage files")
def test_override_reaches_a_stage_through_the_fence(tmp_path):
    env = dict(os.environ, NANOPIPE_HOME=str(tmp_path), SEED="123")
    launcher = [str(ROOT / "nanopipe")]
    subprocess.run(launcher + ["fixture", "--profile", "tiny"], cwd=ROOT, env=env, check=True, capture_output=True)
    result = subprocess.run(launcher + ["run", "pretrain", "--profile", "tiny"], cwd=ROOT, env=env,
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr[-2000:]
    metrics = json.loads((tmp_path / "runs/tiny/03-pretrain/metrics.json").read_text())
    assert metrics["seed"] == 123
    assert not list(Path(os.environ.get("TMPDIR", "/tmp")).glob("tmp.*nanopipe-env*"))
