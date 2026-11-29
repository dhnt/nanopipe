"""Tiny CPU checks for Stage 06 supervised fine-tuning."""
import json
import os
import subprocess
from pathlib import Path

import torch

from nanopipe.core import load_checkpoint
from nanopipe.stages.sft import normalize_conversation

ROOT = Path(__file__).resolve().parents[1]


def invoke(*args: str, home: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=ROOT,
        env={**os.environ, "NANOPIPE_HOME": str(home)},
        text=True,
        capture_output=True,
    )


def test_openai_tool_exchange_uses_masked_nanochat_parts():
    conversation = normalize_conversation({
        "messages": [
            {"role": "user", "content": "run it"},
            {"role": "assistant", "content": "checking", "tool_calls": [
                {"function": {"name": "shell", "arguments": '{"command":"true"}'}}
            ]},
            {"role": "tool", "content": "ok"},
            {"role": "assistant", "content": "done"},
        ]
    })
    parts = conversation["messages"][1]["content"]
    assert [part["type"] for part in parts] == ["text", "python", "python_output", "text"]
    assert '"name":"shell"' in parts[1]["text"]


def test_sft_tiny_trains_and_writes_checkpoint_and_metrics(tmp_path, monkeypatch):
    fixture = invoke("./nanopipe", "fixture", "--profile", "tiny", home=tmp_path)
    assert fixture.returncode == 0, fixture.stderr
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    before, _, _ = load_checkpoint("longctx", "tiny")
    result = invoke("bashy", "--bashsharp", "stages/06-sft.bsh", "--profile", "tiny", home=tmp_path)
    assert result.returncode == 0, result.stderr
    run_dir = tmp_path / "runs/tiny/06-sft"
    assert (run_dir / "DONE").read_text() == "ok\n"
    after, _, meta = load_checkpoint("sft", "tiny")
    assert meta["stage"] == "sft"
    assert any(not torch.equal(before.state_dict()[key], after.state_dict()[key]) for key in before.state_dict())
    record = json.loads((run_dir / "metrics.json").read_text())
    metrics = record["metrics"]
    assert metrics["steps"] == 2
    assert metrics["examples_general"] == 3
    assert metrics["examples_trajectories"] == 1
    assert metrics["supervised_tokens"] > 0
    assert 0 <= metrics["s2_domain_pass_rate_stage05"] <= 1
    assert 0 <= metrics["s2_domain_pass_rate_sft"] <= 1
    assert metrics["train_loss_final"] > 0


def test_sft_refuses_without_stage05_input(tmp_path):
    result = invoke("bashy", "--bashsharp", "stages/06-sft.bsh", "--profile", "tiny", home=tmp_path)
    assert result.returncode == 2
    assert "missing input DONE" in result.stderr
    assert not result.stdout
