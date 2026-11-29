"""Tiny-profile checks for the eval stage: task sets, judges, and the CPU run on the fixture."""
import json
import os
import subprocess
from pathlib import Path

import pytest

from nanopipe.eval import judges, tasks

ROOT = Path(__file__).resolve().parents[1]
KEYS = {"stage", "profile", "seed", "input", "started", "finished", "wall_s", "device", "torch", "peak_mem_bytes", "metrics"}


def invoke(*args, home):
    return subprocess.run(args, cwd=ROOT, env={**os.environ, "NANOPIPE_HOME": str(home)}, text=True, capture_output=True)


def test_task_sets_split_and_manifest():
    manifest = tasks.verify_manifest()
    seen = set()
    for name in tasks.SETS:
        rows = tasks.load_set(name)
        assert {r["split"] for r in rows} == {"train", "heldout"}
        assert manifest["sets"][name]["counts"]["heldout"] >= 3
        for r in rows:
            h = tasks.sha256_text(tasks.normalize(r["prompt"]))
            assert h not in seen, f"duplicate prompt {r['id']}"
            seen.add(h)
    assert tasks.heldout_hashes() == {tasks.sha256_text(tasks.normalize(r["prompt"])) for n in tasks.SETS for r in tasks.load_set(n, "heldout")}


def test_manifest_detects_edits(tmp_path):
    for p in tasks.DATA.glob("*"):
        (tmp_path / p.name).write_bytes(p.read_bytes())
    (tmp_path / "bash.jsonl").write_text((tmp_path / "bash.jsonl").read_text().replace("Write", "Make", 1))
    with pytest.raises(ValueError):
        tasks.verify_manifest(tmp_path)


@pytest.mark.parametrize("name", ["bash", "bashsharp"])
def test_judges_accept_reference_and_reject_wrong(name):
    if name == "bashsharp" and not judges.bashy_available():
        pytest.skip("bashy not on PATH")
    judge = judges.JUDGES[name]
    for row in tasks.load_set(name):
        assert judge(row, "```\n" + row["solution"] + "\n```")["ok"], row["id"]
        assert not judge(row, "echo nonsense")["ok"], row["id"]
        assert not judge(row, "")["ok"], row["id"]


def test_bashsharp_check_catches_syntax_errors():
    if not judges.bashy_available():
        pytest.skip("bashy not on PATH")
    row = tasks.load_set("bashsharp")[0]
    result = judges.judge_bashsharp(row, "x :=\n")
    assert result == {"ok": False, "check": False, "reason": "check"}


def test_store_judge_on_reference_solutions():
    store = judges.StoreRunner()
    try:
        reason = store.preflight()
        if reason:
            pytest.skip(reason)  # reported as skipped in metrics too
        for row in tasks.load_set("todo"):
            assert store.judge(row, row["solution"])["ok"], row["id"]
            assert not store.judge(row, "echo nothing")["ok"], row["id"]
    finally:
        store.close()


def test_eval_on_tiny_fixture(tmp_path):
    assert invoke("./nanopipe", "fixture", "--profile", "tiny", home=tmp_path).returncode == 0
    result = invoke("bashy", "--bashsharp", "stages/00-eval.bsh", "--profile", "tiny", home=tmp_path)
    assert result.returncode == 0, result.stderr
    directory = tmp_path / "runs/tiny/00-eval"
    assert (directory / "DONE").is_file()
    record = json.loads((directory / "metrics.json").read_text())
    assert set(record) == KEYS and record["stage"] == "eval"
    from nanopipe.stages.eval import METRIC_KEYS
    assert set(record["metrics"]) == set(METRIC_KEYS)
    m = record["metrics"]
    assert m["bash_n"] == 3 and m["bash_score"] is not None and m["split"] == "heldout"
    assert m["bashsharp_n"] == 3 and 0 <= m["bashsharp_check_rate"] <= 1
    assert m["params"] > 0 and m["domain_manifest_sha256"]
    assert (m["todo_score"] is None) == ("todo" in m["skipped"])
    # the CLI form works on any checkpoint run directory and prints one JSON object
    result = invoke("./nanopipe", "eval", str(tmp_path / "runs/tiny/06-sft"), "--json", home=tmp_path)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["input"].endswith("06-sft")
    assert set(json.loads(result.stdout)["metrics"]) == set(METRIC_KEYS)


def test_eval_refuses_without_checkpoint(tmp_path):
    result = invoke("bashy", "--bashsharp", "stages/00-eval.bsh", "--profile", "tiny", home=tmp_path)
    assert result.returncode == 2 and result.stderr and not result.stdout
    result = invoke("./nanopipe", "eval", str(tmp_path / "nowhere"), "--json", home=tmp_path)
    assert result.returncode == 2 and not result.stdout


def test_store_runner_removes_read_only_home():
    import os
    import stat
    from nanopipe.eval.judges import StoreRunner
    runner = StoreRunner()
    locked = os.path.join(runner.home, "go", "pkg", "mod")
    os.makedirs(locked)
    with open(os.path.join(locked, "f"), "w", encoding="utf-8") as handle:
        handle.write("x")
    os.chmod(os.path.join(locked, "f"), stat.S_IRUSR)
    os.chmod(locked, stat.S_IRUSR | stat.S_IXUSR)
    runner.close()
    assert not os.path.exists(runner.home)
