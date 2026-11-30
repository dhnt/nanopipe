"""Stage states, notes, control verbs and the run ETA (S758 P3), on the tiny CPU profile."""
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest
import torch

from nanopipe import control, core

ROOT = Path(__file__).resolve().parents[1]
VERB_KEYS = {"ok", "stage", "state", "message"}


def nanopipe(*args, home, **env):
    full = {**os.environ, "NANOPIPE_HOME": str(home), "BASHY_HINTS": "off", **env}
    for key in ("PIPELINE", "STAGES", "SFT_IMPL", "PRETRAIN_IMPL"):
        if key not in env:
            full.pop(key, None)
    return subprocess.run([str(ROOT / "nanopipe"), *args], cwd=ROOT, env=full, text=True, capture_output=True,
                          timeout=300)


def trace(home: Path, name: str) -> Path:
    return home / "trace/tiny" / f'{core.BY_NAME[name]["number"]}-{name}'


def events(home: Path, name: str) -> list[str]:
    path = trace(home, name) / "trace.jsonl"
    return [json.loads(line)["event"] for line in path.read_text().splitlines()] if path.is_file() else []


def ask(home: Path, name: str, action: str) -> None:
    trace(home, name).mkdir(parents=True, exist_ok=True)
    (trace(home, name) / "control").write_text(action + "\n")


def state(home: Path, name: str, **env) -> dict:
    result = nanopipe("status", name, "--json", home=home, **env)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)["stages"][0]


def wait(home: Path, name: str, until, timeout=180, **env) -> dict:
    deadline = time.time() + timeout
    while True:
        row = state(home, name, **env)
        if until(row) or time.time() > deadline:
            return row
        time.sleep(0.5)


@pytest.fixture(scope="module")
def seeded(tmp_path_factory):
    """The tiny fixture with every run directory removed: real data and tokenizer inputs only."""
    home = tmp_path_factory.mktemp("seeded") / "home"
    result = nanopipe("fixture", "--profile", "tiny", home=home)
    assert result.returncode == 0, result.stderr
    shutil.rmtree(home / "runs")
    return home


@pytest.fixture(scope="module")
def fixture_home(tmp_path_factory):
    """The tiny fixture with every stage DONE (random checkpoints)."""
    home = tmp_path_factory.mktemp("fixture") / "home"
    result = nanopipe("fixture", "--profile", "tiny", home=home)
    assert result.returncode == 0, result.stderr
    return home


def copy(source: Path, tmp_path: Path) -> Path:
    home = tmp_path / "home"
    shutil.copytree(source, home)
    return home


def model(home: Path) -> dict:
    return torch.load(home / "runs/tiny/03-pretrain/ckpt/model_000000.pt", map_location="cpu")


# ---------------------------------------------------------------- pause and resume

def test_pause_then_resume_reaches_the_uninterrupted_checkpoint(seeded, tmp_path):
    straight = copy(seeded, tmp_path / "a")
    assert nanopipe("run", "pretrain", "--profile", "tiny", home=straight).returncode == 0

    home = copy(seeded, tmp_path / "b")
    ask(home, "pretrain", "pause")
    paused = nanopipe("run", "pretrain", "--profile", "tiny", home=home)
    assert paused.returncode == 75, paused.stderr
    assert "nanopipe: pretrain: paused (resume point saved)" in paused.stderr
    assert not (trace(home, "pretrain") / "control").exists()          # consumed
    assert not (home / "runs/tiny/03-pretrain/DONE").exists()
    resume_point = torch.load(home / "runs/tiny/03-pretrain/.resume/training.pt", weights_only=False)
    assert resume_point["step"] == 1
    row = state(home, "pretrain")
    assert row["state"] == "paused" and row["resumable"] is True
    assert row["progress"]["step"] == 1 and row["progress"]["total"] == 8
    assert "resume point saved" in row["note"]
    assert row["trace_tail"][-1]["event"] == "paused" and row["trace_tail"][-1]["resumable"] is True

    result = nanopipe("resume", "pretrain", "--json", home=home)
    assert result.returncode == 0, result.stderr
    reply = json.loads(result.stdout)
    assert VERB_KEYS <= reply.keys() and reply["ok"] is True and "resume point" in reply["message"]
    assert (trace(home, "pretrain") / "pid").is_file()
    row = wait(home, "pretrain", lambda r: r["state"] not in ("running", "paused"))
    assert row["state"] == "done", row
    assert events(home, "pretrain") == ["start", "progress", "paused", "start", "progress", "progress", "end"]

    want, got = model(straight), model(home)
    assert want.keys() == got.keys()
    assert all(torch.equal(want[key], got[key]) for key in want)
    assert (straight / "runs/tiny/03-pretrain/ckpt/model_000000.pt").read_bytes() == \
        (home / "runs/tiny/03-pretrain/ckpt/model_000000.pt").read_bytes()
    log = nanopipe("logs", "pretrain", home=home)
    assert log.returncode == 0 and "pretrain step 8/8" in log.stdout


def test_stop_of_a_stage_without_resume_point_and_the_exit_codes(fixture_home, tmp_path):
    home = copy(fixture_home, tmp_path)
    assert nanopipe("pause", "midtrain", home=home).returncode == 3           # not running
    ask(home, "midtrain", "pause")                                             # pause = stop here
    result = nanopipe("run", "midtrain", "--profile", "tiny", home=home)
    assert result.returncode == 76, result.stderr
    assert "midtrain: stopped (not resumable" in result.stderr
    row = state(home, "midtrain")
    assert row["state"] == "stopped" and row["resumable"] is False
    assert "--restart" in row["note"]
    assert row["trace_tail"][-1]["event"] == "stopped" and row["trace_tail"][-1]["requested"] == "pause"

    refused = nanopipe("resume", "midtrain", "--json", home=home)
    assert refused.returncode == 4
    reply = json.loads(refused.stdout)
    assert VERB_KEYS <= reply.keys() and reply["ok"] is False and reply["state"] == "stopped"
    assert nanopipe("resume", "pretrain", home=home).returncode == 2        # done: nothing to resume
    assert nanopipe("stop", "midtrain", "--json", home=home).returncode == 3

    restarted = nanopipe("resume", "midtrain", "--restart", "--json", home=home)
    assert restarted.returncode == 0 and "from the start" in json.loads(restarted.stdout)["message"]
    assert wait(home, "midtrain", lambda r: r["state"] != "running")["state"] == "done"


def test_detached_start_pause_resume_and_stop_now(seeded, tmp_path):
    home = copy(seeded, tmp_path)
    long = {"PRETRAIN_STEPS": "100000", "NANOPIPE_CONTROL_S": "0.1", "NANOPIPE_PROGRESS_S": "0.5"}
    started = nanopipe("start", "pretrain", "--json", home=home, **long)
    assert started.returncode == 0, started.stderr
    assert json.loads(started.stdout)["state"] == "running"
    row = wait(home, "pretrain", lambda r: r["progress"] is not None, **long)
    assert row["state"] == "running" and row["progress"]["total"] == 100000
    again = nanopipe("start", "pretrain", "--json", home=home, **long)
    assert again.returncode == 5 and json.loads(again.stdout)["ok"] is False

    paused = nanopipe("pause", "pretrain", "--json", home=home, **long)
    assert paused.returncode == 0 and json.loads(paused.stdout)["ok"] is True
    row = wait(home, "pretrain", lambda r: r["state"] != "running", **long)
    assert row["state"] == "paused", row
    step = row["progress"]["step"]

    assert nanopipe("resume", "pretrain", home=home, **long).returncode == 0
    row = wait(home, "pretrain", lambda r: r["state"] == "running" and (r["progress"] or {}).get("step", 0) > step,
               **long)
    assert row["state"] == "running"
    stopped = nanopipe("stop", "pretrain", "--now", "--json", home=home, **long)
    assert stopped.returncode == 0 and "SIGTERM" in json.loads(stopped.stdout)["message"]
    row = wait(home, "pretrain", lambda r: r["state"] != "running", **long)
    assert row["state"] == "stopped", row
    assert [e for e in events(home, "pretrain") if e != "progress"] == ["start", "paused", "start", "stopped"]
    tail = nanopipe("logs", "pretrain", "--trace", home=home)
    assert json.loads(tail.stdout.splitlines()[-1])["requested"] == "stop --now"


def test_the_chain_stops_on_pause_and_resume_chain_continues(seeded, tmp_path):
    home = copy(seeded, tmp_path)
    chain = {"STAGES": "pretrain,midtrain"}
    ask(home, "pretrain", "pause")
    result = nanopipe("chain", "--profile", "tiny", home=home, **chain)
    assert result.returncode == 75, result.stderr
    assert state(home, "pretrain", **chain)["state"] == "paused"
    assert state(home, "midtrain", **chain)["state"] == "pending"
    resumed = nanopipe("resume", "--chain", "--json", home=home, **chain)
    assert resumed.returncode == 0, resumed.stderr
    reply = json.loads(resumed.stdout)
    assert reply["stage"] == "pretrain" and (home / "trace/tiny/chain.pid").is_file()
    assert nanopipe("resume", "--chain", home=home, **chain).returncode in (0, 5)   # 5 while it still runs
    row = wait(home, "midtrain", lambda r: r["state"] in ("done", "failed", "refused"), **chain)
    assert row["state"] == "done", (home / "trace/tiny/chain.log").read_text()
    assert state(home, "pretrain", **chain)["state"] == "done"


def test_usage_errors_exit_2():
    for args in (("pause",), ("start",), ("start", "pretrain", "--chain"), ("resume",), ("logs",),
                 ("stop", "--now"), ("eta", "pretrain"), ("pause", "nope")):
        assert nanopipe(*args, home=Path("/nonexistent-home")).returncode == 2, args


# ---------------------------------------------------------------- json shapes

def test_status_and_eta_json_shapes(tmp_path):
    result = nanopipe("status", "pretrain", "--json", home=tmp_path)
    assert result.returncode == 0
    report = json.loads(result.stdout)
    assert {"stages", "eta"} <= report.keys()
    row = report["stages"][0]
    assert {"stage", "number", "state", "note", "progress", "trace_tail"} <= row.keys()
    assert row["state"] == "pending" and row["progress"] is None and row["trace_tail"] == []
    every = json.loads(nanopipe("status", "--json", "--all", home=tmp_path).stdout)
    assert all(r["state"] in control.STATES for r in every["stages"])
    assert {"name", "done", "run_dir", "started", "selected"} <= every["stages"][0].keys()   # the runner's keys stay
    plain = json.loads(nanopipe("status", "--json", home=tmp_path).stdout)                 # the contract's closed form
    assert plain.keys() == {"profile", "home", "stages"} and plain["stages"][0]["state"] == "not_run"
    eta = json.loads(nanopipe("eta", "--json", home=tmp_path).stdout)
    assert {"likely", "latest", "remaining_s", "stages"} <= eta.keys()
    assert eta["remaining_s"].keys() == {"likely", "latest"}
    assert {"stage", "likely_s", "latest_s", "basis"} <= eta["stages"][0].keys()
    stages = json.loads(nanopipe("stages", "--json", "--all", home=tmp_path).stdout)["stages"]
    assert all(s["note"] for s in stages)
    assert json.loads(nanopipe("stages", "--json", home=tmp_path).stdout)["stages"][0].keys().isdisjoint({"note"})


def test_every_implementation_has_a_note():
    for stage in core.STAGES:
        assert set(stage["notes"]) == set(stage["implementations"]), stage["name"]
        assert all(isinstance(n, str) and 20 < len(n) < 160 for n in stage["notes"].values())


# ---------------------------------------------------------------- eta basis

@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    return tmp_path


def record(home: Path, name: str, value: str, started: float) -> None:
    number = core.BY_NAME[name]["number"]
    (home / "runs/tiny" / f"{number}-{name}").mkdir(parents=True, exist_ok=True)
    path = home / "ui-state/tiny" / f"{number}-{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"state": value, "started": control._iso(started), "started_epoch": started}))


def end(home: Path, name: str, *walls: float) -> None:
    for wall in walls:
        core.trace_event(trace(home, name), "end", stage=name, wall_s=wall)


def test_eta_basis_precedence(home, monkeypatch):
    now = time.time()
    monkeypatch.setitem(core.BY_NAME["midtrain"], "estimate_s", {"tiny": 500})
    monkeypatch.setitem(core.BY_NAME["longctx"], "estimate_s", 900)
    # pretrain running, with history and a measured rate: measured wins
    record(home, "pretrain", "running", now - 30)
    (trace(home, "pretrain") / "pid").parent.mkdir(parents=True, exist_ok=True)
    end(home, "pretrain", 100, 300, 200)
    (trace(home, "pretrain") / "progress.json").write_text(json.dumps(
        {"time": control._iso(now), "step": 10, "total": 100, "loss": 1.0, "steps_per_s": 1.0, "eta_s": 90.0}))
    # midtrain: history and a cap: history for likely, the cap bounds latest
    end(home, "midtrain", 100, 140)
    # longctx: only a cap; trajectories: nothing at all
    for name in ("data", "tokenizer"):
        (home / "runs/tiny" / f'{core.BY_NAME[name]["number"]}-{name}').mkdir(parents=True, exist_ok=True)
        (home / "runs/tiny" / f'{core.BY_NAME[name]["number"]}-{name}/DONE').write_text("ok\n")
    report = control.eta("tiny", ["data", "tokenizer", "pretrain", "midtrain", "longctx"], now=now)
    by = {s["stage"]: s for s in report["stages"]}
    assert by["data"] == {"stage": "data", "likely_s": 0, "latest_s": 0, "basis": "done"}
    assert by["pretrain"]["basis"] == "measured" and by["pretrain"]["likely_s"] == pytest.approx(90, abs=2)
    assert by["pretrain"]["latest_s"] == pytest.approx(270, abs=2)      # max history 300 - 30 s elapsed
    assert by["midtrain"] == {"stage": "midtrain", "likely_s": 140.0, "latest_s": 500.0, "basis": "history"}
    assert by["longctx"] == {"stage": "longctx", "likely_s": 900.0, "latest_s": 900.0, "basis": "cap"}
    assert report["remaining_s"]["likely"] == pytest.approx(90 + 140 + 900, abs=2)
    assert report["likely"] is not None and report["latest"] >= report["likely"] and report["unknown"] == []
    unknown = control.eta("tiny", ["pretrain", "trajectories"], now=now)
    assert unknown["unknown"] == ["trajectories"] and unknown["likely"] is None and unknown["latest"] is None
    assert {s["stage"]: s["basis"] for s in unknown["stages"]} == {"pretrain": "measured", "trajectories": "unknown"}


def test_a_dead_runner_is_failed_not_running(home):
    record(home, "sft", "running", time.time() - 10)
    core.trace_event(trace(home, "sft"), "start", stage="sft", pid=2 ** 22 + 12345)  # no such process
    assert control.state("sft", "tiny") == "failed"
    (trace(home, "sft") / "control").write_text("stop\n")
    assert control.state("sft", "tiny") == "stopped"
    record(home, "rm", "running", time.time())                       # starting: no stage process yet
    assert control.state("rm", "tiny") == "running"
    assert control.state("rm", "tiny", selected=False) == "skipped"


# ---------------------------------------------------------------- page

def test_page_renders_states_progress_note_and_eta(tmp_path):
    env = {"PIPELINE": "minimal"}
    payload = json.loads(subprocess.run(
        [str(ROOT / "nanopipe"), "stages", "--profile", "tiny", "--json", "--all"], cwd=ROOT, text=True,
        capture_output=True, env={**os.environ, "NANOPIPE_HOME": str(tmp_path), "BASHY_HINTS": "off", **env}).stdout)
    status = json.loads(nanopipe("status", "--json", "--all", home=tmp_path, **env).stdout)
    rows = {r["name"]: r for r in status["stages"]}
    rows["data"].update(state="done")
    rows["tokenizer"].update(state="paused", note="Paused at step 3/8; resume point saved.")
    rows["pretrain"].update(state="running", note="Running at step 3/8; pause saves a resume point.",
                            progress={"step": 3, "total": 8, "loss": 4.5, "rate": 2.0, "eta_s": 2.5, "updated": "x"})
    rows["midtrain"].update(state="stopped")
    eta = {"likely": "2026-11-30T20:00:00Z", "latest": "2026-11-30T21:30:00Z", "unknown": [],
           "remaining_s": {"likely": 60, "latest": 600},
           "stages": [{"stage": "pretrain", "likely_s": 150, "latest_s": 600, "basis": "measured"}]}
    status.pop("eta")
    result = subprocess.run(["node", str(ROOT / "tests/ui_dom.cjs")], cwd=ROOT, text=True, capture_output=True,
                            input=json.dumps({"stages": payload, "status": status, "eta": eta}))
    assert result.returncode == 0, result.stderr
    dom = json.loads(result.stdout)
    states = {r["name"]: r["state"] for r in dom["actual"]}
    assert (states["data"], states["tokenizer"], states["pretrain"], states["midtrain"]) == \
        ("done", "paused", "running", "stopped")
    circle = {c["name"]: c for c in dom["circles"]}
    assert circle["pretrain"]["text"] == "▶ running" and circle["pretrain"]["progress"] is None   # P7: the bar is the common one
    assert dom["overall"]["bar"] is not None and "pretrain (Pretraining) 37% (step 3 of 8)" in dom["overall"]["line"]
    assert circle["pretrain"]["eta"] == "2 min 30 s left"
    assert circle["tokenizer"]["text"] == "⏸ paused" and circle["midtrain"]["text"] == "■ stopped"
    assert circle["data"]["progress"] is None
    notes = " | ".join(dom["notes"])
    assert "Running at step 3/8" in notes and "Algorithm: Next-token cross-entropy" in notes
    assert "Step 3 of 8 · loss 4.5000 · 2.00 steps/s · ETA 2 min 30 s (measured)" in notes
    assert [c["title"] for c in dom["controls"]] == ["nanopipe pause pretrain --profile tiny --json",
                                                     "nanopipe stop pretrain --profile tiny --json"]
    assert "Finish likely" in dom["summary"] and "at latest" in dom["summary"]
    assert dom["fields"] == ["Run status", "Started", "Finished", "Wall time", "Device", "Implementation", "Input read"]


def test_page_reads_only_cli_keys_and_the_parity_table_is_complete(tmp_path):
    import re
    page = (ROOT / "ui/index.html").read_text()
    script = page.split("<script>")[1].split("</script>")[0]
    status = json.loads(nanopipe("status", "pretrain", "--json", home=tmp_path).stdout)
    eta = json.loads(nanopipe("eta", "--json", home=tmp_path).stdout)
    assert set(re.findall(r"\blive\??\.([A-Za-z_]\w*)", script)) <= set(status["stages"][0])
    assert set(re.findall(r"\btiming\??\.([A-Za-z_]\w*)", script)) <= set(eta)
    assert set(re.findall(r"\bguess\??\.([A-Za-z_]\w*)", script)) <= set(eta["stages"][0])
    assert set(re.findall(r"\bp\??\.([A-Za-z_]\w*)", script)) <= {"step", "total", "loss", "rate", "eta_s", "updated"}
    doc = (ROOT / "docs/ui.md").read_text()
    for row in ("Circle state colour, icon and text", "Running stage progress bar", "Per-stage ETA on each circle",
                "Header finish: likely and at latest", "State meaning", "Algorithm note",
                "Step, loss, rate and stage ETA line", "Pause button (running stage)",
                "Resume button (paused, stopped or failed stage)",
                "Rerun from start button (a stage that is not resumable)", "Stop button (running stage)"):
        assert f"| {row} |" in doc, row
    for verb in ("pause", "resume", "stop"):
        assert f"`nanopipe {verb} NAME" in doc
    bridge = (ROOT / "stages/ui.bsh").read_text()
    assert "str(Path(root)/'nanopipe'),action,stage,'--profile',profile,'--json'" in bridge
