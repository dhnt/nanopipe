"""CPU contract checks for the stage fixture and Bash# entry points."""
import json
import math
import os
import subprocess
from pathlib import Path

import pyarrow.parquet as pq
import torch

from nanopipe.core import STAGES, load_checkpoint

ROOT = Path(__file__).resolve().parents[1]


def invoke(*args, home):
    return subprocess.run(args, cwd=ROOT, env={**os.environ, "NANOPIPE_HOME": str(home)}, text=True, capture_output=True)


def test_stages_and_status(tmp_path):
    result = invoke("./nanopipe", "stages", "--json", home=tmp_path)
    assert result.returncode == 0, result.stderr
    full = json.loads((ROOT / "stages/pipelines.yaml").read_text())["pipelines"]["full"]
    assert [s["name"] for s in json.loads(result.stdout)["stages"]] == full
    result = invoke("./nanopipe", "status", "--json", home=tmp_path)
    assert result.returncode == 0
    assert not any(s["done"] for s in json.loads(result.stdout)["stages"])


def test_fixture_is_loadable_and_every_stub_runs(tmp_path, monkeypatch):
    result = invoke("./nanopipe", "fixture", "--profile", "tiny", home=tmp_path)
    assert result.returncode == 0, result.stderr
    assert pq.read_table(tmp_path / "data/tiny/shard_00000.parquet").column("text").to_pylist()
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    model, tokenizer, meta = load_checkpoint("pretrain", "tiny")
    assert meta["model_config"]["vocab_size"] == tokenizer.get_vocab_size()
    with torch.no_grad():
        output = model(torch.tensor([tokenizer.encode("a small test")[:4]]))
    assert output.shape[-1] == tokenizer.get_vocab_size()
    previous_weight = model.state_dict()["lm_head.weight"]
    for stage in STAGES:
        name = stage["name"]
        result = invoke("bashy", "--bashsharp", f'stages/{stage["file"]}', "--profile", "tiny", home=tmp_path)
        assert result.returncode == 0, (name, result.stdout, result.stderr)
        directory = tmp_path / "runs" / "tiny" / f'{stage["number"]}-{name}'
        assert (directory / "DONE").is_file()
        metrics = json.loads((directory / "metrics.json").read_text())
        assert set(metrics) == {"stage", "profile", "seed", "input", "started", "finished", "wall_s", "device", "torch", "peak_mem_bytes", "metrics"}
        assert metrics["stage"] == name
        assert metrics["device"] == "cpu"
        trace = [json.loads(line) for line in (tmp_path / "trace/tiny" / directory.name / "trace.jsonl").read_text().splitlines()]
        assert [trace[0]["event"], trace[-1]["event"]] == ["start", "end"], (name, trace)   # S758 P2
        assert trace[-1]["wall_s"] >= 0 and {e["event"] for e in trace} <= {"start", "progress", "end"}
        if stage["kind"] == "checkpoint":
            # Stages now train, so weights may change; the contract is that every
            # checkpoint-producing stage writes a loadable nanochat checkpoint of the same shape.
            loaded, _, _ = load_checkpoint(name, "tiny")
            assert loaded.state_dict()["lm_head.weight"].shape == model.state_dict()["lm_head.weight"].shape


def test_each_stage_refuses_missing_input(tmp_path):
    for stage in STAGES:
        if stage["name"] in ("eval", "data"):
            continue
        result = invoke("bashy", "--bashsharp", f'stages/{stage["file"]}', "--profile", "tiny", home=tmp_path)
        assert result.returncode == 2, (stage["name"], result.stdout, result.stderr)
        assert result.stderr and not result.stdout


def test_stubbed_commands_error(tmp_path):
    for command in ("eval", "chat", "serve", "stop"):
        args = [command, "checkpoint"] if command == "eval" else [command]
        result = invoke("./nanopipe", *args, home=tmp_path)
        assert result.returncode == 2
        assert result.stderr and not result.stdout
