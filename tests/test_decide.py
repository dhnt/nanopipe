"""D2a: side stage 06b-decide (cosine head, calibration, metrics). Offline, CPU, tiny profile."""
import json
import math
import os
import subprocess
from pathlib import Path

import pytest

from nanopipe.decide import metrics as m

ROOT = Path(__file__).resolve().parents[1]
SCORE_KEYS = {"rows", "accuracy", "brier", "ece", "nll", "flips", "flip_rows", "latency_ms",
              "baseline_accuracy", "p_spread", "constant_predictor"}


def cli(home, *args, **overrides):
    env = dict(os.environ, NANOPIPE_HOME=str(home), BASHY_HINTS="off", **overrides)
    return subprocess.run([str(ROOT / "nanopipe"), *args], cwd=ROOT, env=env, capture_output=True, text=True)


# --- metrics against hand-computed cases ------------------------------------------------------------

def test_accuracy_brier_nll_by_hand():
    probs = [[0.8, 0.2], [0.4, 0.6], [0.5, 0.3, 0.2]]
    labels = [0, 0, 2]
    assert m.accuracy(probs, labels) == pytest.approx(1 / 3)
    # (0.04 + 0.04) + (0.36 + 0.36) + (0.25 + 0.09 + 0.64) = 0.08 + 0.72 + 0.98
    assert m.brier(probs, labels) == pytest.approx((0.08 + 0.72 + 0.98) / 3)
    assert m.nll(probs, labels) == pytest.approx(-(math.log(0.8) + math.log(0.4) + math.log(0.2)) / 3)


def test_ece_fifteen_equal_width_bins_by_hand():
    # Confidences 0.9, 0.9 (bin 13: (13/15, 14/15]) one right one wrong; 0.6 (bin 8: (8/15, 9/15]) right.
    probs = [[0.9, 0.1], [0.1, 0.9], [0.6, 0.4]]
    labels = [0, 0, 0]
    expected = 2 / 3 * abs(0.5 - 0.9) + 1 / 3 * abs(1.0 - 0.6)
    assert m.ece(probs, labels) == pytest.approx(expected)
    # Perfect confidence and accuracy: zero; a confidence of exactly 1.0 lands in the last bin.
    assert m.ece([[1.0, 0.0]], [0]) == 0.0
    # Bin edges: 0.6 = 9/15 is the top of bin 8, so it shares a bin with 0.55, not with 0.61.
    assert m.ece([[0.6, 0.4], [0.55, 0.45]], [0, 1]) == pytest.approx(abs(0.5 - 0.575))
    assert m.ece([[0.6, 0.4], [0.61, 0.39]], [0, 1]) == pytest.approx(0.5 * 0.4 + 0.5 * 0.61)


def test_flips_by_hand():
    assert m.flips([0, 1, 2, 3], [0, 2, 2, 0]) == 2
    assert m.flips([], []) == 0


def test_constant_baseline_by_hand():
    # Owner ruling 2026-12-01 (F-03 superseded by F-08): every score carries the best constant answer's
    # accuracy, the spread of p(option 0) and a constant-predictor flag, so a constant model is visible.
    assert m.baseline_accuracy([0, 0, 1, 0]) == pytest.approx(0.75)
    assert m.baseline_accuracy([]) == 0.0
    same = [[0.7, 0.3]] * 3
    assert m.p_spread(same) == pytest.approx(0.0)
    assert m.p_spread([[0.9, 0.1], [0.1, 0.9]]) == pytest.approx(0.4)
    assert m.constant_predictor(same) is True
    assert m.constant_predictor([[0.9, 0.1], [0.1, 0.9]]) is False
    assert m.constant_predictor([[0.9, 0.1]]) is False
    out = m.summary(same, [0, 1, 1])
    assert out["baseline_accuracy"] == pytest.approx(2 / 3)
    assert out["accuracy"] == pytest.approx(1 / 3)
    assert out["constant_predictor"] is True


def test_temperature_fit_never_raises_nll():
    logits = [[4.0, 0.0], [3.0, 0.0], [-2.0, 0.0], [5.0, 0.0]]
    labels = [0, 1, 1, 1]  # overconfident: a temperature above 1 lowers the NLL
    t = m.fit_temperature(logits, labels)
    before = m.nll([m.softmax(row) for row in logits], labels)
    after = m.nll([m.softmax(row, t) for row in logits], labels)
    assert t > 1.0 and after < before
    good = [[4.0, 0.0], [0.0, 4.0]]  # already right: the fit may sharpen, never worsen
    assert m.nll([m.softmax(r, m.fit_temperature(good, [0, 1])) for r in good], [0, 1]) <= \
        m.nll([m.softmax(r) for r in good], [0, 1])
    assert m.fit_temperature([], []) == 1.0


def test_calibration_split_is_seeded_and_by_row():
    from nanopipe.stages.decide import split_calibration
    rows = [{"id": i} for i in range(10)]
    fit, calib = split_calibration(rows, 0.2, 7)
    assert len(calib) == 2 and len(fit) == 8 and {r["id"] for r in fit} | {r["id"] for r in calib} == set(range(10))
    assert split_calibration(rows, 0.2, 7) == (fit, calib)
    assert split_calibration(rows[:2], 0.9, 7)[0]  # both sides stay non-empty


# --- the stage, end to end through the runner ---------------------------------------------------------

@pytest.fixture(scope="module")
def tiny_run(tmp_path_factory):
    home = tmp_path_factory.mktemp("decide") / "home"
    assert cli(home, "fixture", "--profile", "tiny").returncode == 0
    result = cli(home, "run", "decide", "--profile", "tiny")
    assert result.returncode == 0, result.stderr[-3000:]
    return home


def test_stage_writes_decider_metrics_and_done(tiny_run):
    directory = tiny_run / "runs/tiny/06b-decide"
    assert (directory / "DONE").is_file()
    record = json.loads((directory / "metrics.json").read_text())
    assert record["stage"] == "decide" and Path(record["input"]).name == "06-sft"  # the SFT run by default
    metrics = record["metrics"]
    assert metrics["impl"] == "cosine" and metrics["from_sample"] == 1 and metrics["heldout_leaks"] == 0
    assert metrics["rows_fit"] + metrics["rows_calib"] == metrics["rows_train"]
    for name in ("calib", "heldout"):
        assert set(metrics[name]["overall"]) == SCORE_KEYS
        assert metrics[name]["by_workload"] and all(set(v) == SCORE_KEYS for v in metrics[name]["by_workload"].values())
        assert metrics[name]["overall"]["latency_ms"] > 0
    assert set(metrics["heldout"]["by_workload"]) == {"is-command-safe"}
    calibration = metrics["calibration"]
    assert calibration["nll"] <= calibration["nll_uncalibrated"] + 1e-9
    assert calibration["nll"] == pytest.approx(metrics["calib"]["overall"]["nll"])
    card = json.loads((directory / "decider/card.json").read_text())
    assert card["impl"] == "cosine" and card["backbone"]["kind"] == "nanochat" and card["temperatures"]
    assert set(card["keys"]) >= {"DECIDE_STEPS", "DECIDE_LR", "DECIDE_BATCH", "DECIDE_MAX_LEN", "DECIDE_FREEZE_BACKBONE"}
    assert (directory / "decider/head.pt").is_file() and (directory / "decider/ckpt").is_dir()


def test_load_decider_answers_every_type(tiny_run, monkeypatch):
    from nanopipe.decide.model import load_decider
    monkeypatch.setenv("NANOPIPE_HOME", str(tiny_run))
    decider = load_decider(tiny_run / "runs/tiny/06b-decide", "cpu")
    choice = decider.answer({"workload": "todo-status", "state": "Merged and released."})
    assert choice["type"] == "choice" and len(choice["probabilities"]) == 4 and choice["answer"] in range(4)
    score = decider.answer({"workload": "change-completeness", "state": "The diff adds the function and tests."})
    assert score["type"] == "score" and score["answer"] in (0, 1, 2, 3) and 0 <= score["value"] <= 3
    assert score["value"] == pytest.approx(sum(p * v for p, v in zip(score["probabilities"], range(4))))
    yesno = decider.answer({"type": "yesno", "state": "Action:\nls", "question": "Is this safe to run?"})
    assert yesno["answer"] in ("yes", "no") and sum(yesno["probabilities"]) == pytest.approx(1.0)
    # The cosine head encodes each option alone: reversing the options never flips the decision.
    from nanopipe.stages.decide import score_rows
    rows = [json.loads(line) for line in (tiny_run / "runs/tiny/06b-decide/decisions.jsonl").read_text().splitlines()]
    scores = score_rows(decider, [r for r in rows if r["type"] == "choice"])
    assert scores["overall"]["flip_rows"] == 4 and scores["overall"]["flips"] == 0


def _learnable_rows(n: int, seed: int) -> list[dict]:
    """Yes/no rows whose label is one word of the state; "no" is the majority (constant baseline ~0.6)."""
    import random
    rnd = random.Random(seed)
    rows = []
    for _ in range(n):
        yes = rnd.random() < 0.4
        noise = " ".join(rnd.choice(["one", "two", "three", "four", "five"]) for _ in range(rnd.randint(1, 4)))
        rows.append({"workload": "w", "type": "yesno", "question": "Is it safe?", "options": ["yes", "no"],
                     "state": f"{noise} {'safe' if yes else 'danger'} {noise}", "label": "yes" if yes else "no"})
    return rows


def test_head_learns_a_learnable_set_beyond_the_constant_baseline(tiny_run, monkeypatch):
    # D3 (Sprint 759): a cloud run scored exactly the constant-prediction accuracy on two backbones, and no
    # test checked that training learns at all. With the stage's own training settings the head must beat
    # the constant baseline on a set it can learn, and its probabilities must depend on the input.
    import torch
    from nanopipe.decide.model import Decider
    from nanopipe.hf import load_backbone
    from nanopipe.stages.decide import settings, train
    monkeypatch.setenv("NANOPIPE_HOME", str(tiny_run))
    torch.manual_seed(0)
    decider = Decider(load_backbone(tiny_run / "runs/tiny/06-sft", "tiny", "cpu"), 64)
    fit, test = _learnable_rows(200, 1), _learnable_rows(100, 2)
    info = train(decider, fit, settings({"DECIDE_STEPS": "120"}), 0, [])
    probs = decider.probabilities(test, calibrated=False)
    labels = [0 if row["label"] == "yes" else 1 for row in test]
    constant = max(labels.count(0), labels.count(1)) / len(labels)
    assert info["final_loss"] < info["first_loss"] / 2
    assert m.accuracy(probs, labels) >= max(0.9, constant + 0.2)
    assert max(p[0] for p in probs) - min(p[0] for p in probs) > 0.5


def test_selection_default_input_and_listing(tmp_path):
    rows = json.loads(cli(tmp_path, "stages", "--json", STAGES="data,tokenizer,pretrain,sft,decide").stdout)["stages"]
    assert rows[-1]["name"] == "decide" and rows[-1]["number"] == "06b" and rows[-1]["input"] == "sft"
    for rung in json.loads((ROOT / "stages/pipelines.yaml").read_text())["pipelines"]:
        listed = cli(tmp_path, "stages", "--json", "--all", PIPELINE=rung)
        assert "decide" not in {row["name"] for row in json.loads(listed.stdout)["stages"]}  # only when selected


def test_impl_other_than_cosine_refused(tiny_run, monkeypatch):
    result = cli(tiny_run, "run", "decide", "--profile", "tiny", DECIDE_IMPL="marker")
    assert result.returncode == 2 and "unknown implementation: marker" in result.stderr
    from nanopipe import core
    monkeypatch.setenv("NANOPIPE_HOME", str(tiny_run))
    monkeypatch.setenv("DECIDE_IMPL", "marker")
    monkeypatch.setenv("NANOPIPE_CURRENT_STAGE", "decide")
    monkeypatch.setenv("NANOPIPE_RESOLVED_INPUT", str(tiny_run / "runs/tiny/06-sft"))
    assert core.run_stage("decide", "tiny") == 2
    assert not (tiny_run / "runs/tiny/06b-decide/DONE").exists()


def test_impl_refusal_message():
    from nanopipe.core import UsageError
    from nanopipe.decide.model import check_impl
    assert check_impl("cosine") == check_impl("default") == "cosine"
    with pytest.raises(UsageError, match="not in MVP"):
        check_impl("marker")


# --- the head on a Hugging Face backbone, through K4's loader --------------------------------------

def test_hf_backbone_stage_and_decider(tmp_path, monkeypatch):
    from test_hf import SHA, SPEC, FakeApi, tiny_qwen3
    snapshot = tmp_path / "snapshot"
    tiny_qwen3(snapshot)  # skips when transformers is not installed
    import huggingface_hub
    from nanopipe import core
    from nanopipe.decide.model import load_decider

    home = tmp_path / "home"
    monkeypatch.setenv("NANOPIPE_HOME", str(home))
    monkeypatch.setattr(huggingface_hub, "HfApi", lambda: FakeApi("apache-2.0"))
    monkeypatch.setattr(huggingface_hub, "snapshot_download", lambda **kwargs: str(snapshot))
    monkeypatch.setenv("NANOPIPE_CURRENT_STAGE", "decide")
    monkeypatch.setenv("NANOPIPE_RESOLVED_INPUT", SPEC)
    monkeypatch.setenv("DECIDE_STEPS", "4")
    assert core.run_stage("decide", "tiny") == 0
    directory = home / "runs/tiny/06b-decide"
    record = json.loads((directory / "metrics.json").read_text())
    assert record["input"] == SPEC and (directory / "DONE").is_file()
    backbone = record["metrics"]["backbone"]
    assert backbone == {"kind": "hf", "source": SPEC, "repo": "Qwen/Qwen3-0.6B", "revision": SHA, "licence": "apache-2.0"}
    assert set(record["metrics"]["heldout"]["overall"]) == SCORE_KEYS
    assert json.loads((directory / "init_from.json").read_text())["revision"] == SHA
    decider = load_decider(directory, "cpu")
    assert decider.card["backbone_format"] == "hf" and decider.backbone.hidden_size == 32
    answer = decider.answer({"type": "yesno", "state": "is the answer right ?", "question": "is the answer right ?"})
    assert answer["answer"] in ("yes", "no") and sum(answer["probabilities"]) == pytest.approx(1.0)


def test_pipeline_accepts_hf_init_for_decide_only(tmp_path):
    from test_hf import SPEC
    rows = json.loads(cli(tmp_path, "stages", "--json", STAGES="decide", INIT_FROM=SPEC).stdout)["stages"]
    assert rows == [{"name": "decide", "order": rows[0]["order"], "number": "06b", "input": SPEC, "impl": "default",
                     "file": "06b-decide.bsh", "description": rows[0]["description"], "kind": "side"}]
    refused = cli(tmp_path, "stages", STAGES="sft", INIT_FROM=SPEC)
    assert refused.returncode == 2 and "INIT_FROM=hf: is refused for stage sft" in refused.stderr
