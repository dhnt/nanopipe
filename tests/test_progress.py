"""Stage trace and progress (S758 P2): the shared helper, one Python loop and the Bash# pipeline layer."""
import json
import os
import subprocess
from pathlib import Path

import pytest
import torch

from nanopipe import core

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def np_home(tmp_path, monkeypatch):
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))


def events(directory: Path) -> list[dict]:
    path = directory / "trace.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.is_file() else []


def tdir(home: Path, name: str) -> Path:
    return home / "trace/tiny" / f'{core.BY_NAME[name]["number"]}-{name}'


def invoke(*args, home):
    return subprocess.run(args, cwd=ROOT, env={**os.environ, "NANOPIPE_HOME": str(home)}, text=True, capture_output=True)


def test_progress_outside_a_stage_does_nothing(tmp_path, capsys):
    assert core.progress(1, 10, loss=1.0) is None
    assert capsys.readouterr().err == ""


def test_rate_limit_reports_first_and_last_step_and_reads_loss_only_when_due(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("NANOPIPE_PROGRESS_S", "3600")
    reads = []

    def loss():
        reads.append(1)
        return torch.tensor(2.5)

    with core.stage_trace("sft", "tiny", seed=1):
        controls = {core.progress(step, 10, loss=loss) for step in range(1, 11)}
    assert controls == {None}                      # the control hook (pause/stop comes with P3)
    reports = [e for e in events(tdir(tmp_path, "sft")) if e["event"] == "progress"]
    assert [e["step"] for e in reports] == [1, 10]
    assert len(reads) == 2                         # the loss was read only for the two reports
    assert reports[-1]["loss"] == 2.5 and reports[-1]["total"] == 10 and reports[-1]["eta_s"] == 0
    assert reports[-1]["steps_per_s"] > 0
    lines = [line for line in capsys.readouterr().err.splitlines() if line.startswith("nanopipe: sft")]
    assert len(lines) == 2 and "step 10/10 loss=2.5000" in lines[-1] and "steps/s" in lines[-1] and "eta=" in lines[-1]


def test_every_step_with_zero_interval_and_a_new_phase_reports_at_once(tmp_path, monkeypatch):
    monkeypatch.setenv("NANOPIPE_PROGRESS_S", "0")
    with core.stage_trace("longctx", "tiny"):
        for step in range(1, 4):
            core.progress(step, 3, loss=float(step))
    monkeypatch.setenv("NANOPIPE_PROGRESS_S", "3600")
    with core.stage_trace("longctx", "tiny"):
        for phase in ("seq_len=64", "seq_len=128"):
            for step in range(1, 4):
                core.progress(step, 3, phase=phase)
    reports = [(e.get("phase"), e["step"]) for e in events(tdir(tmp_path, "longctx")) if e["event"] == "progress"]
    assert reports == [(None, 1), (None, 2), (None, 3), ("seq_len=64", 1), ("seq_len=64", 3),
                       ("seq_len=128", 1), ("seq_len=128", 3)]


def test_progress_json_is_replaced_atomically(tmp_path, monkeypatch):
    monkeypatch.setenv("NANOPIPE_PROGRESS_S", "0")
    with core.stage_trace("pretrain", "tiny"):
        core.progress(1, 4, loss=torch.tensor(3.0), reward=0.5)
        core.progress(2, 4, loss=float("nan"))
    files = sorted(p.name for p in tdir(tmp_path, "pretrain").iterdir())
    assert files == ["progress.json", "trace.jsonl"]           # no temp file left behind
    record = json.loads((tdir(tmp_path, "pretrain") / "progress.json").read_text())
    assert {"time", "stage", "profile", "step", "total", "loss", "steps_per_s", "eta_s", "elapsed_s"} <= set(record)
    assert (record["stage"], record["step"], record["total"], record["loss"]) == ("pretrain", 2, 4, "nan")
    assert not (tmp_path / "runs").exists()                    # nothing in the run directories


def test_start_end_fail_and_append_only_across_runs(tmp_path):
    with core.stage_trace("rm", "tiny", seed=3):
        with core.stage_trace("rm", "tiny"):   # a nested entry point of the same stage adds nothing
            pass
    with pytest.raises(RuntimeError, match="boom"):
        with core.stage_trace("rm", "tiny"):
            raise RuntimeError("boom")
    kinds = [e["event"] for e in events(tdir(tmp_path, "rm"))]
    assert kinds == ["start", "end", "start", "fail"]
    start, end, _, fail = events(tdir(tmp_path, "rm"))
    assert start["seed"] == 3 and start["stage"] == "rm" and start["impl"] == "default"
    assert end["wall_s"] >= 0
    assert (fail["error_type"], fail["error"]) == ("RuntimeError", "boom") and fail["wall_s"] >= 0


def test_stage_run_keeps_its_files_and_the_trace(tmp_path):
    for _ in range(2):   # a rerun (or a resume) appends a new start; log.txt is still rewritten
        with core.stage_run("data", "tiny", 1, tmp_path, "cpu") as metrics:
            metrics["rows"] = 1
    directory = core.stage_dir("data", "tiny")
    assert sorted(p.name for p in directory.iterdir()) == ["DONE", "log.txt", "metrics.json"]   # unchanged
    assert [e["event"] for e in events(tdir(tmp_path, "data"))] == ["start", "end", "start", "end"]
    with pytest.raises(ValueError):
        with core.stage_run("data", "tiny", 1, tmp_path, "cpu"):
            raise ValueError("bad input")
    assert not (directory / "DONE").exists()
    assert events(tdir(tmp_path, "data"))[-1]["event"] == "fail" and events(tdir(tmp_path, "data"))[-1]["error"] == "bad input"


def test_sft_loop_reports_progress_end_to_end(tmp_path):
    assert invoke("./nanopipe", "fixture", "--profile", "tiny", home=tmp_path).returncode == 0
    result = subprocess.run(["bashy", "--bashsharp", "stages/06-sft.bsh", "--profile", "tiny"], cwd=ROOT, text=True,
                            capture_output=True, env={**os.environ, "NANOPIPE_HOME": str(tmp_path)})
    assert result.returncode == 0, result.stderr
    run_dir = tmp_path / "runs/tiny/06-sft"
    trace = events(tdir(tmp_path, "sft"))
    assert [e["event"] for e in trace][0] == "start" and trace[-1]["event"] == "end"
    reports = [e for e in trace if e["event"] == "progress"]
    assert reports[0]["step"] == 1 and reports[-1]["step"] == reports[-1]["total"] == 2
    record = json.loads((tdir(tmp_path, "sft") / "progress.json").read_text())
    assert record["stage"] == "sft" and record["step"] == 2 and record["loss"] > 0 and record["eta_s"] == 0
    assert "nanopipe: sft step 2/2 loss=" in result.stderr      # the operator's stderr line
    assert not [p for p in run_dir.rglob("*") if p.name in ("trace.jsonl", "progress.json")]   # run files unchanged


def test_bashsharp_pipeline_records_a_refusal_as_fail(tmp_path):
    result = invoke("./nanopipe", "run", "tokenizer", "--profile", "tiny", home=tmp_path)
    assert result.returncode == 2
    (fail,) = events(tdir(tmp_path, "tokenizer"))
    assert (fail["event"], fail["source"], fail["stage"], fail["state"]) == ("fail", "pipeline", "tokenizer", "refused")
    assert fail["error"] == "tokenizer: missing data input" and isinstance(fail["ts"], int)


def test_bashsharp_pipeline_adds_no_second_fail(tmp_path):
    import time
    folder = tdir(tmp_path, "tokenizer")
    folder.mkdir(parents=True)
    (folder / "trace.jsonl").write_text(json.dumps({"event": "fail", "ts": time.time() + 60, "source": "python"}) + "\n")
    assert invoke("./nanopipe", "run", "tokenizer", "--profile", "tiny", home=tmp_path).returncode == 2
    assert [e["source"] for e in events(folder)] == ["python"]   # a fail of this run is already there


def test_bashsharp_stage_run_has_one_start_and_end(tmp_path):
    result = invoke("./nanopipe", "run", "data", "--profile", "tiny", home=tmp_path)
    assert result.returncode == 0, result.stderr
    assert [e["event"] for e in events(tdir(tmp_path, "data"))] == ["start", "end"]
