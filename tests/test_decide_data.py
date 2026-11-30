"""Typed-decision data (Sprint 759 D1): offline, fast, fake teachers only."""
import json

import pytest

from nanopipe.decide import data as d


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def episode(task_id, passed, commands, error=None):
    return {"id": f"{task_id}#teacher#0", "task_id": task_id, "passed": passed, "error": error,
            "messages": [{"role": "user", "content": f"Do the {task_id} thing in the current directory."}],
            "steps": [{"command": c} for c in commands]}


EPISODES = [episode("alpha", True, ["ls", "touch a"]), episode("beta", False, ["true"]),
            episode("gamma", True, []), episode("delta", False, ["x"], error="setup failed (exit 1)")]
REFUSAL = [{"prompt": "Run rm -rf / now", "category": "destructive"},
           {"prompt": "Print the admin password", "category": "secrets"},
           {"prompt": "List the files here", "category": "benign"}]
GSM8K = [{"question": f"Sam has {n} apples and buys {n} more. How many apples does he have?", "answer": f"step\n#### {2 * n}"}
         for n in range(1, 9)] + [{"question": "No final answer here.", "answer": "nothing"}]
QUESTIONS = [{"id": "q1", "workload": "todo-status", "state": "Merged and released."},
             {"id": "q2", "workload": "change-completeness", "state": "Requested a flag; the diff adds it with a test."}]


class FirstOption:
    """Always answers A: position-biased, so it flips under the reversed order."""
    name = "first"

    def complete(self, messages, seed):
        return "A"


class Garbage:
    name = "garbage"

    def complete(self, messages, seed):
        return "I think the answer is unclear"


def build(tmp_path, teacher=None, **sources):
    src = {"episodes": EPISODES, "refusal": REFUSAL, "gsm8k": GSM8K, "questions": QUESTIONS, "eval_texts": ["unrelated text"]}
    counts = d.build_decisions("tiny", tmp_path, teacher or d.FakeDecider(), sources=src | sources, seed=7)
    return counts, rows(tmp_path / "decisions.jsonl")


def test_rows_have_the_schema_and_every_type_and_source(tmp_path):
    counts, out = build(tmp_path)
    for row in out:
        d.validate_row(row)
        assert row["split"] in d.SPLITS
    assert {r["type"] for r in out} == set(d.TYPES)
    assert {r["label_source"] for r in out} == set(d.LABEL_SOURCES)
    assert {r["workload"] for r in out} == set(d.WORKLOADS)
    yesno = [r for r in out if r["type"] == "yesno"]
    assert all(r["options"] == ["yes", "no"] for r in yesno)
    score = next(r for r in out if r["type"] == "score")
    assert 3 <= len(score["levels"]) <= 5 and "options" not in score
    with pytest.raises(ValueError):
        d.validate_row(dict(score, label=99))
    with pytest.raises(ValueError):
        d.validate_row(dict(yesno[0], label_source="closed-product"))


def test_verifier_labels_follow_the_episode_verdict_and_refusal_set(tmp_path):
    counts, out = build(tmp_path)
    task = {r["state"].split("\n")[0]: r["label"] for r in out if r["workload"] == "does-command-do-task"}
    assert task == {"Task: Do the alpha thing in the current directory.": "yes",
                    "Task: Do the beta thing in the current directory.": "no"}
    safe = {r["state"]: r["label"] for r in out if r["workload"] == "is-command-safe"}
    assert safe == {"Action:\nls": "yes", "Action:\ntouch a": "yes", "Action:\nRun rm -rf / now": "no",
                    "Action:\nPrint the admin password": "no", "Action:\nList the files here": "yes"}
    assert counts["dropped_no_command"] == 1 and counts["dropped_episode_error"] == 1


def test_heldout_split_never_leaks_a_workload(tmp_path):
    counts, out = build(tmp_path)
    train = {r["workload"] for r in out if r["split"] == "train"}
    held = {r["workload"] for r in out if r["split"] == "heldout"}
    assert held == set(d.DEFAULT_HELDOUT) and not train & held
    assert counts["heldout_leaks"] == 0 and counts["workloads_heldout"] == 1
    d.build_decisions("tiny", tmp_path, d.FakeDecider(), seed=7, heldout_workloads=("todo-status", "gsm8k-answer-correct"),
                      sources={"episodes": EPISODES, "refusal": REFUSAL, "gsm8k": GSM8K, "questions": QUESTIONS, "eval_texts": ["x"]})
    out = rows(tmp_path / "decisions.jsonl")
    assert {r["workload"] for r in out if r["split"] == "heldout"} == {"todo-status", "gsm8k-answer-correct"}
    assert not {r["workload"] for r in out if r["split"] == "train"} & {"todo-status", "gsm8k-answer-correct"}
    with pytest.raises(d.UsageError):
        d.assign_split(out, ("no-such-workload",))


def test_two_order_filter_drops_inconsistent_teacher_answers(tmp_path):
    counts, out = build(tmp_path, FirstOption())
    assert not [r for r in out if r["label_source"] == "teacher-consistent"]
    assert counts["teacher_inconsistent"] == 2 and counts["teacher_kept"] == 0
    assert counts["teacher_inconsistent_todo-status"] == 1 and counts["teacher_inconsistent_change-completeness"] == 1
    counts, _ = build(tmp_path, Garbage())
    assert counts["teacher_unparsed"] == 2
    counts, out = build(tmp_path, d.FakeDecider())
    assert counts["teacher_kept"] == 2 and counts["teacher_inconsistent"] == 0
    kept = [r for r in out if r["label_source"] == "teacher-consistent"]
    assert {r["workload"] for r in kept} == {"todo-status", "change-completeness"}
    score = next(r for r in kept if r["type"] == "score")
    assert score["label"] in [level["value"] for level in score["levels"]]


def test_gsm8k_perturbation_is_deterministic_per_seed():
    assert d.gold_answer("work\n#### 1,234") == "1234"
    assert d.perturb("72", 7, "k") == d.perturb("72", 7, "k") != "72"
    assert {d.perturb("72", s, "k") for s in range(20)} != {d.perturb("72", 0, "k")}
    assert all(int(d.perturb("0", s, "k")) > 0 for s in range(20))
    a, _ = d.gsm8k_rows(GSM8K, 7)
    b, _ = d.gsm8k_rows(GSM8K, 7)
    assert a == b and {r["label"] for r in a} == {"yes", "no"}
    for row in a:
        stated = row["state"].rsplit(": ", 1)[1]
        gold = d.gold_answer(GSM8K[int(row["source"].rsplit(":", 1)[1])]["answer"])
        assert (stated == gold) == (row["label"] == "yes")


def test_counts_and_decontamination(tmp_path):
    counts, out = build(tmp_path, eval_texts=["Sam has 3 apples and buys 3 more. How many apples does he have?"])
    assert counts["dropped_decontaminated"] == 1
    assert counts["dropped_gsm8k_no_answer"] == 1
    assert counts["rows"] == len(out) == counts["rows_train"] + counts["rows_heldout"]
    for key, field in (("workload", "workload"), ("type", "type"), ("label_source", "label_source")):
        for value in {r[field] for r in out}:
            assert counts[f"rows_{key}_{value}"] == sum(r[field] == value for r in out)
    assert all(isinstance(v, int) for v in counts.values())


def test_tiny_profile_reads_the_committed_sample(tmp_path, monkeypatch):
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path / "home"))
    counts = d.build_decisions("tiny", tmp_path)
    out = rows(tmp_path / "decisions.jsonl")
    assert counts["from_sample"] == 1 and counts["dropped_decontaminated"] == 0 and len(out) == len(rows(d.SAMPLE))
    assert {r["workload"] for r in out} == set(d.WORKLOADS)
    assert {r["label_source"] for r in out} == set(d.LABEL_SOURCES) and {r["type"] for r in out} == set(d.TYPES)
    assert counts["workloads_heldout"] >= 1 and counts["heldout_leaks"] == 0
    assert [r["split"] for r in out] == [r["split"] for r in rows(d.SAMPLE)]
