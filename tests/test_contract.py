import json
import os
import subprocess
from pathlib import Path

from nanopipe.core import STAGES

ROOT = Path(__file__).resolve().parents[1]


def invoke(*args, home):
    return subprocess.run(args, cwd=ROOT, env={**os.environ, "NANOPIPE_HOME": str(home)}, text=True, capture_output=True)


def test_stages_and_status(tmp_path):
    result = invoke("./nanopipe", "stages", "--json", home=tmp_path)
    assert result.returncode == 0, result.stderr
    assert [s["name"] for s in json.loads(result.stdout)["stages"]] == [s["name"] for s in STAGES]
    result = invoke("./nanopipe", "status", "--json", home=tmp_path)
    assert result.returncode == 0
    assert not any(s["done"] for s in json.loads(result.stdout)["stages"])


def test_each_stage_requires_input_and_fixture_runs(tmp_path):
    for stage in STAGES:
        name = stage["name"]
        if stage["input_stage"] or name == "tokenizer":
            result = invoke("bashy", "--bashsharp", f'stages/{stage["number"]:02d}-{name}.bsh', "--profile", "tiny", home=tmp_path)
            assert result.returncode == 2, (name, result.stdout, result.stderr)
            assert result.stderr
    result = invoke("./nanopipe", "fixture", "--profile", "tiny", home=tmp_path)
    assert result.returncode == 0, result.stderr
    for stage in STAGES:
        name = stage["name"]
        result = invoke("bashy", "--bashsharp", f'stages/{stage["number"]:02d}-{name}.bsh', "--profile", "tiny", home=tmp_path)
        assert result.returncode == 0, (name, result.stdout, result.stderr)
        directory = tmp_path / "runs" / "tiny" / f'{stage["number"]:02d}-{name}'
        assert (directory / "DONE").is_file()
        metrics = json.loads((directory / "metrics.json").read_text())
        assert set(metrics) == {"stage", "profile", "seed", "input", "started", "finished", "wall_s", "device", "torch", "peak_mem_bytes", "metrics"}
        assert metrics["stage"] == name
        assert metrics["device"] == "cpu"


def test_stubbed_commands_error(tmp_path):
    for command in ("eval", "chat", "serve", "stop"):
        args = [command, "checkpoint"] if command == "eval" else [command]
        result = invoke("./nanopipe", *args, home=tmp_path)
        assert result.returncode == 2
        assert result.stderr and not result.stdout
