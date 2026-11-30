"""D2b: `nanopipe decide --json` answers one typed question with the decider of a completed decide run.
Offline, CPU, tiny profile."""
import json
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def cli(home, *args, stdin="", **overrides):
    env = dict(os.environ, NANOPIPE_HOME=str(home), BASHY_HINTS="off", **overrides)
    return subprocess.run([str(ROOT / "nanopipe"), *args], cwd=ROOT, env=env, input=stdin,
                          capture_output=True, text=True)


@pytest.fixture(scope="module")
def tiny_run(tmp_path_factory):
    home = tmp_path_factory.mktemp("decide-cli") / "home"
    assert cli(home, "fixture", "--profile", "tiny").returncode == 0
    result = cli(home, "run", "decide", "--profile", "tiny")
    assert result.returncode == 0, result.stderr[-3000:]
    return home


QUESTIONS = [
    ({"type": "yesno", "state": "Action:\nls", "question": "Is this safe to run?"}, "yesno", 2),
    ({"workload": "todo-status", "state": "Merged and released."}, "choice", 4),
    ({"workload": "change-completeness", "state": "The diff adds the function and tests."}, "score", 4),
    ({"type": "choice", "state": "s", "question": "Which?", "options": ["a", "b", "c"]}, "choice", 3),
]


@pytest.mark.parametrize("question,kind,count", QUESTIONS)
def test_decide_json_answers(tiny_run, question, kind, count):
    result = cli(tiny_run, "decide", "--profile", "tiny", "--json", stdin=json.dumps(question))
    assert result.returncode == 0, result.stderr[-3000:]
    lines = result.stdout.splitlines()
    assert len(lines) == 1  # exactly one JSON line; loading logs go to stderr
    answer = json.loads(lines[0])
    probs = answer["probabilities"]
    assert answer["type"] == kind and len(probs) == count and sum(probs) == pytest.approx(1.0)
    top = max(range(count), key=probs.__getitem__)
    if kind == "yesno":
        assert set(answer) == {"type", "probabilities", "answer"} and answer["answer"] == ["yes", "no"][top]
    elif kind == "choice":
        assert set(answer) == {"type", "probabilities", "answer"} and answer["answer"] == top
    else:
        assert set(answer) == {"type", "probabilities", "answer", "value"} and answer["answer"] == top
        assert answer["value"] == pytest.approx(sum(p * v for p, v in enumerate(probs)))


def test_decide_matches_load_decider(tiny_run, monkeypatch):
    from nanopipe.decide.model import load_decider
    monkeypatch.setenv("NANOPIPE_HOME", str(tiny_run))
    question = {"workload": "todo-status", "state": "Merged and released."}
    expected = load_decider(tiny_run / "runs/tiny/06b-decide", "cpu").answer(question)
    result = cli(tiny_run, "decide", "--profile", "tiny", "--json", stdin=json.dumps(question))
    got = json.loads(result.stdout)
    assert got["answer"] == expected["answer"] and got["probabilities"] == pytest.approx(expected["probabilities"])


def test_decide_run_option_and_text_form(tiny_run, tmp_path):
    question = json.dumps({"workload": "change-completeness", "state": "Only a stub."})
    # --run picks the run explicitly; NANOPIPE_HOME still supplies the tokenizer.
    by_run = cli(tiny_run, "decide", "--profile", "tiny", "--run", str(tiny_run / "runs/tiny/06b-decide"), "--json",
                 stdin=question)
    by_profile = cli(tiny_run, "decide", "--profile", "tiny", "--json", stdin=question)
    assert by_run.returncode == 0 and json.loads(by_run.stdout) == json.loads(by_profile.stdout)
    text = cli(tiny_run, "decide", "--profile", "tiny", stdin=question)
    assert text.returncode == 0 and text.stdout.startswith("type: score\nanswer: ")
    missing = cli(tiny_run, "decide", "--profile", "tiny", "--run", str(tmp_path), "--json", stdin=question)
    assert missing.returncode == 2 and "no completed decide run at" in missing.stderr and not missing.stdout


@pytest.mark.parametrize("stdin,message", [
    ("", "not valid JSON"),
    ("not json", "not valid JSON"),
    ("[1, 2]", "one JSON object"),
    ('{"type": "maybe", "state": "s", "question": "q"}', "question type must be one of"),
    ('{"type": "yesno", "question": "q"}', "text fields state and question"),
    ('{"type": "choice", "state": "s", "question": "q", "options": ["only"]}', "at least two options"),
    ('{"type": "choice", "state": "s", "question": "q", "options": [1, 2]}', "options must be a list of strings"),
    ('{"type": "score", "state": "s", "question": "q", "levels": [{"value": 0}, {"value": 1}]}', "levels must be"),
])
def test_decide_refuses_invalid_question(tiny_run, stdin, message):
    result = cli(tiny_run, "decide", "--profile", "tiny", "--json", stdin=stdin)
    assert result.returncode == 2 and result.stderr.startswith("nanopipe: decide: ") and message in result.stderr
    assert not result.stdout


def test_decide_refuses_without_completed_run(tmp_path):
    question = json.dumps({"type": "yesno", "state": "s", "question": "q"})
    result = cli(tmp_path, "decide", "--profile", "tiny", "--json", stdin=question)
    assert result.returncode == 2 and "no completed decide run for profile tiny" in result.stderr and not result.stdout
    assert cli(tmp_path, "decide", "--bogus").returncode == 2
