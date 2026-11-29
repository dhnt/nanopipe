"""End-to-end chain: every stage runs on the previous stage's real output (no fixture checkpoints).

Regression guard for the S13 integration finding: the CLI/dag path once fell back to a passthrough
stub for stages whose module had no `run_stage` handler, so the chain "passed" without training.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHAIN = ["data", "tokenizer", "pretrain", "midtrain", "longctx", "trajectories", "sft", "rm",
         "dpo", "rlvr", "agent-rl", "distill", "release"]


@pytest.mark.skipif(shutil.which("bashy") is None, reason="bashy is required to run stage files")
def test_tiny_chain_runs_every_stage_for_real(tmp_path):
    env = dict(os.environ, NANOPIPE_HOME=str(tmp_path), PROFILE="tiny")
    nanopipe = [str(ROOT / ".venv" / "bin" / "python"), str(ROOT / "nanopipe")]
    if not Path(nanopipe[0]).exists():
        nanopipe[0] = "python"
    subprocess.run(nanopipe + ["fixture", "--profile", "tiny"], cwd=ROOT, env=env, check=True,
                   capture_output=True)
    shutil.rmtree(tmp_path / "runs")  # keep only the fixture's seed data; stages must make the rest
    for stage in CHAIN:
        result = subprocess.run(nanopipe + ["run", stage, "--profile", "tiny"], cwd=ROOT, env=env,
                                capture_output=True, text=True)
        assert result.returncode == 0, (stage, result.stderr[-2000:])
    for directory in sorted((tmp_path / "runs" / "tiny").iterdir()):
        metrics = json.loads((directory / "metrics.json").read_text())
        assert (directory / "DONE").is_file(), directory.name
        assert not metrics["metrics"].get("stub"), f"{directory.name} ran as a passthrough stub"
