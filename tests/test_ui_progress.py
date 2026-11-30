"""P7 (286afde43006): active-stage ring, one common progress bar with overall and stage percent, and the stage glossary."""
import json
import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "ui/index.html").read_text()
STYLE = HTML.split("<style>")[1].split("</style>")[0]
SCRIPT = HTML.split("<script>")[1].split("</script>")[0].replace("poll();setInterval(poll,2000);", "")


def overall_percent(chosen, eta):
    """Call the page's own overallPercent(chosen, eta) in node."""
    driver = r"""const vm=require('vm');const input=JSON.parse(require('fs').readFileSync(0,'utf8'));
const document={querySelector:()=>({}),createElement:()=>({})};const ctx={document,Date,JSON,Math,Number,String,Error,fetch:()=>{},setInterval:()=>{}};
vm.runInNewContext(input.script+'\nglobalThis.out=overallPercent(globalThis.chosen,globalThis.eta);',Object.assign(ctx,{chosen:input.chosen,eta:input.eta}));
console.log(JSON.stringify(ctx.out??null))"""
    out = subprocess.run(["node", "-e", driver], input=json.dumps({"script": SCRIPT, "chosen": chosen, "eta": eta}),
                         text=True, capture_output=True)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def timing(likely, unknown=()):
    return {"likely": None, "latest": None, "unknown": list(unknown), "remaining_s": {"likely": likely, "latest": likely}, "stages": []}


DONE, RUN = {"state": "done", "wall_s": 30}, {"state": "running", "wall_s": 10}


@pytest.mark.parametrize("chosen, eta, expected", [
    ([DONE, RUN, {"state": "pending", "wall_s": None}], timing(60), 40),          # (30 + 10) / (40 + 60)
    ([DONE, {"state": "running", "wall_s": 1}], timing(2), 93),                   # 31 / 33 = 93.9 -> floor, never rounded up
    ([DONE, {"state": "paused", "wall_s": 10}], timing(60), 33),                  # a paused stage's time is not done time
    ([DONE, {"state": "skipped", "wall_s": 99}, RUN], timing(60), 40),            # only done and running count
    ([DONE, RUN], timing(0), 100),                                                # nothing left
    ([DONE, RUN], timing(None, ["pretrain"]), None),                              # a stage without estimate: unknown
    ([DONE, RUN], timing(60, ["pretrain"]), None),                                # unknown wins over a stray number
    ([DONE, RUN], None, None),                                                    # no ETA data at all
    ([{"state": "running", "wall_s": None}], timing(0), None),                    # 0 / 0 is unknown, not 100 %
])
def test_overall_percent_is_time_weighted_and_honest(chosen, eta, expected):
    assert overall_percent(chosen, eta) == expected


def _render(tmp_path, updates, eta):
    env = {**os.environ, "NANOPIPE_HOME": str(tmp_path), "BASHY_HINTS": "off", "PIPELINE": "minimal"}
    cli = lambda *a: json.loads(subprocess.run([str(ROOT / "nanopipe"), *a, "--profile", "tiny", "--json", "--all"],
                                               cwd=ROOT, text=True, capture_output=True, env=env).stdout)
    payload, status = cli("stages"), cli("status")
    status.pop("eta", None)
    rows = {r["name"]: r for r in status["stages"]}
    for name, values in updates.items():
        rows[name].update(values)
    out = subprocess.run(["node", str(ROOT / "tests/ui_dom.cjs")], cwd=ROOT, text=True, capture_output=True,
                         input=json.dumps({"stages": payload, "status": status, "eta": eta}))
    assert out.returncode == 0, out.stderr
    return payload, json.loads(out.stdout)


STEP = {"step": 2, "total": 8, "loss": 4.0, "rate": 1.0, "eta_s": 6, "updated": "x"}
KNOWN = {"likely": "2026-11-30T20:00:00Z", "latest": "2026-11-30T21:30:00Z", "unknown": [],
         "remaining_s": {"likely": 40, "latest": 500},
         "stages": [{"stage": "pretrain", "likely_s": 40, "latest_s": 500, "basis": "measured"}]}


def test_common_bar_shows_overall_stage_and_the_header_finish(tmp_path):
    _, dom = _render(tmp_path, {"data": {"state": "done", "wall_s": 30}, "tokenizer": {"state": "done", "wall_s": 20},
                                "pretrain": {"state": "running", "wall_s": 10, "progress": STEP}}, KNOWN)
    bar = dom["overall"]
    assert bar["hidden"] is False and bar["bar"] == [60, 100] and bar["label"] == "Overall progress"
    head, stage, finish = bar["line"].split(" · ")
    assert (head, stage) == ("Overall 60%", "pretrain (Pretraining) 25% (step 2 of 8)")
    assert finish.startswith("done ≈ ") and finish.replace("done ≈", "Finish likely") == dom["summary"].rsplit(" · ", 1)[-1]
    assert all(c["progress"] is None for c in dom["circles"])                    # no per-circle bars


def test_common_bar_unknown_shows_the_stage_percent_only(tmp_path):
    eta = dict(KNOWN, likely=None, latest=None, unknown=["pretrain"], remaining_s={"likely": None, "latest": None})
    _, dom = _render(tmp_path, {"data": {"state": "done", "wall_s": 30},
                                "tokenizer": {"state": "running", "wall_s": 10, "progress": STEP}}, eta)
    bar = dom["overall"]
    assert bar["bar"] == [25, 100] and bar["label"] == "tokenizer progress (overall unknown)"
    assert bar["line"] == "Overall unknown (no estimate for pretrain) · tokenizer 25% (step 2 of 8) · finish unknown"
    assert "%" not in bar["line"].split(" · ")[0]


def test_common_bar_for_a_paused_stage_and_without_a_step_report(tmp_path):
    _, dom = _render(tmp_path, {"data": {"state": "done", "wall_s": 30}, "tokenizer": {"state": "done", "wall_s": 20},
                                "pretrain": {"state": "paused", "wall_s": 10, "progress": STEP}}, KNOWN)
    assert dom["overall"]["line"].startswith("Overall 55% · pretrain (Pretraining) paused at 25% (step 2 of 8) · ")
    _, dom = _render(tmp_path, {"pretrain": {"state": "running", "wall_s": 10, "progress": None}}, KNOWN)
    assert "pretrain (Pretraining) (no step report yet)" in dom["overall"]["line"]
    assert dom["overall"]["bar"][0] == 20                                         # 10 / (10 + 40)


def test_common_bar_is_hidden_when_nothing_is_active(tmp_path):
    _, dom = _render(tmp_path, {"data": {"state": "done", "wall_s": 30}, "tokenizer": {"state": "stopped"}}, KNOWN)
    assert dom["overall"]["hidden"] is True and dom["overall"]["line"] is None


def _rules(style):
    return re.findall(r"([^{}@]+)\{([^{}]*)\}", style)


def test_ring_blinks_when_running_is_steady_when_paused_and_respects_reduced_motion():
    reduced = re.search(r"@media \(prefers-reduced-motion:reduce\)\{(.*?\})\}", STYLE)
    assert reduced and "animation:none" in reduced.group(1)
    rules = _rules(STYLE.replace(reduced.group(0), ""))
    ring = lambda state: [b for s, b in rules if f"[data-state={state}]:before" in s]
    assert any("border:" in b for b in ring("running")) and any("animation:" in b for b in ring("running"))
    assert any("border:" in b for b in ring("paused")) and not any("animation:" in b for b in ring("paused"))
    assert not any("data-state=pending]:before" in s for s, _ in rules)
    assert "<progress" not in HTML and "progress=" not in SCRIPT.replace("createElement('progress')", "")


def test_glossary_comes_from_the_registry_through_stages_all(tmp_path):
    registry = {s["name"]: s for s in json.loads((ROOT / "stages/stages.yaml").read_text())["stages"]}
    assert all(1 <= len(re.findall(r"[.!?](\s|$)", s["explain"])) <= 3 for s in registry.values())
    for name, spelled in {"sft": "Supervised fine-tuning", "dpo": "Direct preference optimization",
                          "rlvr": "Reinforcement learning from verifiable rewards", "rm": "Reward model",
                          "agent-rl": "Agent reinforcement learning", "longctx": "Long-context extension",
                          "midtrain": "Mid-training"}.items():
        assert registry[name]["full_name"] == spelled
    env = {**os.environ, "NANOPIPE_HOME": str(tmp_path), "BASHY_HINTS": "off"}
    plain = json.loads(subprocess.run([str(ROOT / "nanopipe"), "stages", "--json"], cwd=ROOT, text=True,
                                      capture_output=True, env=env).stdout)
    assert not any({"full_name", "explain"} & row.keys() for row in plain["stages"])  # P-02 stays closed
    payload, dom = _render(tmp_path, {}, None)
    rows = {r["name"]: r for r in payload["stages"]}
    assert rows["sft"]["full_name"] == "Supervised fine-tuning" and rows["sft"]["explain"] == registry["sft"]["explain"]
    assert dom["heading"] == "03 · pretrain · Pretraining"
    assert dom["glossary"] == {"summary": "What is pretrain?", "text": registry["pretrain"]["explain"], "open": False}
    names = [s["name"] for s in payload["stages"]]
    assert dom["titles"][names.index("dpo")] == "dpo · Direct preference optimization"
    labels = {r["name"]: r["label"] for r in dom["actual"]}
    assert labels["sft"].startswith("06 sft (Supervised fine-tuning): ")
    assert labels["data"].startswith("01 data: ")                                  # no full name: label unchanged
    assert "full_name" not in SCRIPT.split("const circleLabel")[0]                 # glossary text is not hard-coded
    assert "Supervised fine-tuning" not in HTML
