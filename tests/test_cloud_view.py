"""S758 P10: the console follows a cloud run. The bridge's payload from a status.json fixture, drawn by the page."""
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOW = 1_800_000_000.0

from nanopipe.cloudview import registry, state  # noqa: E402

KNOWN = registry(ROOT / "stages/stages.yaml")


def job_status(age=30.0, **extra):
    """status.json of a job run (A/B job) as pass1.bsh writes it, `age` seconds after its last beat."""
    status = {
        "run_id": "pass1-ab", "state": "running", "stage": "job: j3-jepa-l1 sft", "updated": NOW - age, "beat_s": 60,
        "job": "tools/cloud/jobs/ab-758-759.bsh", "restored_from": "pass1-full",
        "stages": [],
        "steps": [{"name": "j3-default sft", "state": "done", "wall_s": 100, "started": NOW - 900},
                  {"name": "j3-default eval", "state": "done", "wall_s": 400, "started": NOW - 800},
                  {"name": "j3-jepa-l1 sft", "state": "running", "wall_s": 50, "started": NOW - 120},
                  {"name": "j3-jepa-l1 eval", "state": "pending", "wall_s": None}],
        "progress": {"stage": "sft", "step": 30, "total": 120, "loss": 2.5, "eta_s": 90, "steps_per_s": 1.0,
                     "time": "2027-01-15T08:00:00+00:00"},
        "eta": {"likely": "2027-01-15T09:00:00Z", "latest": "2027-01-15T09:30:00Z", "basis": "job",
                "remaining_s": {"likely": 600, "latest": 900}, "deadline": "2027-01-15T12:00:00Z", "beyond_deadline": False},
        "spend": {"rate_usd_h": 1.891, "started": "x", "elapsed_s": 1800, "spent_usd": 0.95, "stop_usd": 40,
                  "projected_usd": {"likely": 1.26, "latest": 1.42}},
    }
    status.update(extra)
    return status


def dom(payload):
    out = subprocess.run(["node", str(ROOT / "tests/ui_dom.cjs")], cwd=ROOT, text=True, capture_output=True,
                         input=json.dumps(payload))
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_a_job_run_renders_its_steps_percent_eta_and_spend():
    payload = state(job_status(), NOW, 60, "pass1-ab", KNOWN)
    cloud = payload["cloud"]
    assert (cloud["stale"], cloud["age_s"], cloud["mode"], cloud["active"]) == (False, 30, "job", "j3-jepa-l1 sft")
    assert cloud["overall_percent"] == 75                                       # 1800 / (1800 + 600)
    rows = payload["status"]["stages"]
    assert [(r["name"], r["state"]) for r in rows] == [("j3-default sft", "done"), ("j3-default eval", "done"),
                                                       ("j3-jepa-l1 sft", "running"), ("j3-jepa-l1 eval", "pending")]
    assert rows[2]["progress"]["step"] == 30 and rows[2]["wall_s"] == 120          # elapsed from its start, not the beat's
    assert all(r["progress"] is None for i, r in enumerate(rows) if i != 2)
    assert payload["stages"]["stages"][2]["full_name"] == "Supervised fine-tuning"  # the glossary of the step's stage
    assert payload["eta"]["basis"] == "job" and payload["eta"]["likely"] == "2027-01-15T09:00:00Z"
    view = dom(payload)
    assert [c["text"] for c in view["circles"]] == ["✓ done", "✓ done", "▶ running", "○ pending"]
    assert [a["state"] for a in view["actual"]] == ["done", "done", "running", "pending"]
    bar = view["overall"]
    assert bar["hidden"] is False and bar["bar"] == [75, 100]
    head, step, finish = bar["line"].split(" · ")
    assert (head, step) == ("Overall 75%", "j3-jepa-l1 sft (Supervised fine-tuning) 25% (step 30 of 120)")
    assert finish.startswith("done ≈ ") and finish.endswith("(basis: job)") and ", at latest " in finish
    summary = view["summary"].split(" · ")
    assert summary[:5] == ["Cloud run pass1-ab", "running", "2 of 4 job steps done", "Current: j3-jepa-l1 sft", "updated 30 s ago"]
    assert summary[5] == "spent USD 0.95 of the USD 40.00 stop, projected USD 1.26 at the likely finish, USD 1.42 at the latest"
    assert summary[-1].startswith("Finish likely ") and summary[-1].endswith("(basis: job)")
    assert view["controls"] == []                                               # read only: steering is CLI only
    assert any(code.startswith("tools/cloud/pass1.bsh stop 'pass1-ab'") for code in view["clicked"]["commands"])


def test_a_progress_report_of_an_earlier_step_is_not_shown():
    old = dict(job_status()["progress"], time="2020-01-01T00:00:00+00:00")       # older than the running step's start
    rows = state(job_status(progress=old), NOW, 60, "pass1-ab", KNOWN)["status"]["stages"]
    assert rows[2]["progress"] is None
    other = dict(job_status()["progress"], stage="eval")                         # another stage's report
    assert state(job_status(progress=other), NOW, 60, "pass1-ab", KNOWN)["status"]["stages"][2]["progress"] is None


def test_a_stale_status_is_shown_as_stale_with_its_age_and_no_progress():
    payload = state(job_status(age=121), NOW, 60, "pass1-ab", KNOWN)            # over two beats of 60 s
    cloud = payload["cloud"]
    assert cloud["stale"] is True and cloud["age_s"] == 121 and cloud["overall_percent"] is None
    assert payload["eta"] is None and all(r["progress"] is None for r in payload["status"]["stages"])
    assert [r["state"] for r in payload["status"]["stages"]] == ["done", "done", "unknown", "pending"]
    view = dom(payload)
    assert view["overall"]["hidden"] is True                                    # no current bar
    assert [c["eta"] for c in view["circles"]] == ["", "", "", ""]
    assert view["circles"][2]["text"] == "? unknown"
    summary = view["summary"]
    assert "STALE: the status is 2 min 1 s old" in summary and "updated" not in summary
    assert summary.endswith("finish unknown (no fresh status)") and "projected" not in summary
    assert "(as of the last status)" in summary
    assert state(job_status(age=119), NOW, 60, "pass1-ab", KNOWN)["cloud"]["stale"] is False


def test_a_missing_status_is_stale():
    payload = state(None, NOW, 60, "pass1-ab", KNOWN)
    assert payload["cloud"]["missing"] is True and payload["cloud"]["stale"] is True and payload["status"]["stages"] == []
    assert dom(payload)["summary"].startswith("Cloud run pass1-ab · STALE: no status yet")


def chain_status(**extra):
    status = {"run_id": "pass1-x", "state": "running", "stage": "pretrain", "updated": NOW - 10, "beat_s": 60,
              "plan": ["data", "tokenizer", "pretrain", "sft"],
              "stages": [{"name": "data", "kind": "stage", "rc": 0, "wall_s": 200, "result": "ok"},
                         {"name": "tokenizer", "kind": "stage", "rc": 0, "wall_s": 20, "result": "ok"},
                         {"name": "tokenizer", "kind": "eval", "rc": 0, "wall_s": 5, "result": "ok"}],
              "progress": {"stage": "pretrain", "step": 10, "total": 40, "time": "t"},
              "eta": {"likely": "2027-01-15T09:00:00Z", "latest": "2027-01-15T09:30:00Z", "basis": "nanopipe eta",
                      "remaining_s": {"likely": 300, "latest": 600},
                      "stages": [{"stage": "pretrain", "likely_s": 200, "basis": "measured"}]},
              "spend": {"elapsed_s": 700, "spent_usd": 0.4, "stop_usd": 40, "projected_usd": {"likely": 0.5, "latest": 0.6}}}
    status.update(extra)
    return status


def test_a_chain_run_draws_its_planned_stages():
    payload = state(chain_status(), NOW, 60, "pass1-x", KNOWN)
    assert [(s["number"], s["name"]) for s in payload["stages"]["stages"]] == [("01", "data"), ("02", "tokenizer"), ("03", "pretrain"), ("06", "sft")]
    assert [r["state"] for r in payload["status"]["stages"]] == ["done", "done", "running", "pending"]
    assert payload["status"]["stages"][2]["progress"]["step"] == 10 and payload["cloud"]["overall_percent"] == 70
    view = dom(payload)
    assert view["overall"]["line"].startswith("Overall 70% · pretrain (Pretraining) 25% (step 10 of 40) · done ≈ ")
    assert view["circles"][2]["eta"] == "3 min 20 s left"


def test_an_ended_cloud_run_shows_when_it_finished_and_no_eta():
    payload = state(chain_status(state="done", stage="sft", updated=NOW - 5000), NOW, 60, "pass1-x", KNOWN)
    assert payload["cloud"]["ended"] is True and payload["cloud"]["stale"] is False and payload["eta"] is None
    summary = dom(payload)["summary"]
    assert summary.split(" · ")[-1].startswith("Finished ") and "likely" not in summary and "latest" not in summary


def test_an_ended_local_run_shows_finished_and_the_sum_of_stage_walls(tmp_path):
    # Owner, 2026-11-30: a finished run's header said "Finish likely <now>, at latest <now>" and "36077 s elapsed".
    # Cause: the header always printed eta.likely, which `nanopipe eta` sets to now when nothing is left; the
    # elapsed figure was already the sum of the stage walls (not a span) but carried no label.
    env = {**os.environ, "NANOPIPE_HOME": str(tmp_path), "BASHY_HINTS": "off", "PIPELINE": "minimal"}
    cli = lambda *a: json.loads(subprocess.run([str(ROOT / "nanopipe"), *a, "--profile", "tiny", "--json", "--all"],
                                               cwd=ROOT, text=True, capture_output=True, env=env).stdout)
    stages, status = cli("stages"), cli("status")
    status.pop("eta", None)
    ends = {"data": "2026-11-30T11:00:00+00:00", "tokenizer": "2026-11-30T12:00:00+00:00", "pretrain": "2026-12-01T02:52:29+00:00"}
    for row in status["stages"]:
        if row["selected"]:
            row.update(state="done", wall_s=1800, finished=ends[row["name"]])
    now = "2026-12-01T04:13:38Z"
    eta = {"likely": now, "latest": now, "remaining_s": {"likely": 0, "latest": 0}, "unknown": [], "stages": []}
    summary = dom({"stages": stages, "status": status, "eta": eta})["summary"]
    parts = summary.split(" · ")
    assert "3 of 3 stages done" in parts and "run time 1 h 30 min (sum of stage walls)" in parts
    assert parts[-1].startswith("Finished ") and "likely" not in summary and "latest" not in summary
