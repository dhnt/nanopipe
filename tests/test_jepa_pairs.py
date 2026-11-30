"""Offline checks for the LLM-JEPA paired-view builder (Sprint 758, story J1)."""
import json
from pathlib import Path

import pytest

from nanopipe.core import UsageError, profile_values
from nanopipe.eval.tasks import load_set
from nanopipe.jepa import pairs
from nanopipe.stages.sft import normalize_conversation

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data/sft/tiny_jepa_pairs.jsonl"
SYSTEM = "You are working in a shell sandbox."


def rows(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def episode(prompt, *commands, passed=True):
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
    for command in commands:
        messages.append({"role": "assistant", "content": f"Next step.\n```bash\n{command}\n```"})
        messages.append({"role": "user", "content": "exit_code: 0"})
    messages.append({"role": "assistant", "content": "DONE"})
    return {"id": prompt[:8], "task_id": prompt[:8], "passed": passed, "messages": messages}


@pytest.fixture
def tiny(tmp_path, monkeypatch):
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("NANOPIPE_SELECTED_STAGES", raising=False)
    monkeypatch.delenv("NANOPIPE_RESOLVED_INPUT", raising=False)
    monkeypatch.delenv("NANOPIPE_CURRENT_STAGE", raising=False)
    return tmp_path


def test_tiny_build_reproduces_the_committed_sample(tiny):
    counts = pairs.build_pairs("tiny", tiny)
    out = tiny / pairs.FILENAME
    assert out.read_bytes() == SAMPLE.read_bytes()
    assert {r["source"] for r in rows(out)} == {"trajectories", "gsm8k"}
    assert counts["jepa_pairs_trajectories"] == 1
    assert counts["jepa_pairs_gsm8k"] == 4
    assert counts["jepa_pairs_total"] == 5
    assert counts["jepa_pairs_contaminated"] == 0
    assert counts["jepa_pairs_trajectories_reason"] == ""
    trajectory = next(r for r in rows(out) if r["source"] == "trajectories")
    assert trajectory == {"text": "Use a tool to print hello.", "code": "printf hello", "source": "trajectories"}


def test_only_passing_trajectories_are_used_and_contaminated_rows_dropped(tiny, monkeypatch):
    heldout = load_set("bash", "heldout")[0]["prompt"]
    gsm8k_test = json.loads((ROOT / "src/nanopipe/eval/samples.json").read_text())["gsm8k"][0]
    trajectories = [
        episode("Count the lines of notes.txt into count.txt.", "wc -l < notes.txt > count.txt", "cat count.txt"),
        episode("Remove the scratch directory.", "rm -r scratch", passed=False),
        episode(heldout, "true"),
        episode("Count the lines of notes.txt into count.txt.", "wc -l < notes.txt > count.txt", "cat count.txt"),
        episode("Say nothing at all."),
    ]
    directory = tiny / "home/runs/tiny/05a-trajectories"
    directory.mkdir(parents=True)
    (directory / "sft.jsonl").write_text("".join(json.dumps(t) + "\n" for t in trajectories))
    gsm8k = tiny / "gsm8k.jsonl"
    gsm8k.write_text("".join(json.dumps(r) + "\n" for r in [
        {"text": "Ann has 3 pens and buys 4 more. How many pens?", "code": "3 + 4 = <<3+4=7>>7\n#### 7",
         "source": "gsm8k"},
        {"text": gsm8k_test["question"], "code": gsm8k_test["answer"], "source": "gsm8k"},
        {"text": "This row comes from another source.", "code": "x", "source": "other"},
    ]))
    monkeypatch.setattr(pairs, "TINY_PAIRS", gsm8k)
    monkeypatch.setenv("NANOPIPE_SELECTED_STAGES", ",trajectories,sft,")
    counts = pairs.build_pairs("tiny", tiny / "out" / pairs.FILENAME)
    built = rows(tiny / "out" / pairs.FILENAME)
    texts = {r["text"] for r in built}
    assert "Remove the scratch directory." not in texts
    assert heldout not in texts and gsm8k_test["question"] not in texts
    assert {"text": "Count the lines of notes.txt into count.txt.", "source": "trajectories",
            "code": "wc -l < notes.txt > count.txt\ncat count.txt"} in built
    assert counts["jepa_pairs_trajectories_passing"] == 4
    assert counts["jepa_pairs_trajectories_no_code"] == 1
    assert counts["jepa_pairs_trajectories_input"] == 3
    assert counts["jepa_pairs_trajectories_contaminated"] == 1
    assert counts["jepa_pairs_trajectories_duplicates"] == 1
    assert counts["jepa_pairs_trajectories"] == 1
    assert counts["jepa_pairs_gsm8k_input"] == 2
    assert counts["jepa_pairs_gsm8k_contaminated"] == 1
    assert counts["jepa_pairs_gsm8k"] == 1
    assert counts["jepa_pairs_contaminated"] == 2
    assert counts["jepa_pairs_total"] == len(built) == 2


def test_output_is_deterministic_for_a_seed(tiny):
    first = pairs.build_pairs("tiny", tiny / "a.jsonl", seed=7)
    second = pairs.build_pairs("tiny", tiny / "b.jsonl", seed=7)
    assert (tiny / "a.jsonl").read_bytes() == (tiny / "b.jsonl").read_bytes()
    assert first == second
    orders = set()
    for seed in range(6):
        pairs.build_pairs("tiny", tiny / "c.jsonl", seed=seed)
        built = rows(tiny / "c.jsonl")
        assert sorted(map(json.dumps, built)) == sorted(map(json.dumps, rows(SAMPLE)))
        orders.add(tuple(r["text"] for r in built))
    assert len(orders) > 1


def test_profile_keys_cap_select_and_validate(tiny):
    base = profile_values("tiny")
    capped = pairs.build_pairs("tiny", tiny / "c.jsonl", values=base | {"SFT_JEPA_PAIRS_GSM8K_MAX": "2"})
    assert capped["jepa_pairs_gsm8k"] == 2 and capped["jepa_pairs_total"] == 3
    only = pairs.build_pairs("tiny", tiny / "g.jsonl", values=base | {"SFT_JEPA_PAIRS_SOURCES": "gsm8k"})
    assert only["jepa_pairs_trajectories"] == 0
    assert only["jepa_pairs_trajectories_reason"] == "source not selected"
    assert {r["source"] for r in rows(tiny / "g.jsonl")} == {"gsm8k"}
    for bad in ({"SFT_JEPA_PAIRS_SOURCES": "nl-rx"}, {"SFT_JEPA_PAIRS_GSM8K_MAX": "-1"},
                {"DATA_DECONTAM_N": "5"}):
        with pytest.raises(UsageError):
            pairs.build_pairs("tiny", tiny / "x.jsonl", values=base | bad)


def test_tool_call_trajectories_yield_their_command():
    conversation = normalize_conversation({"messages": [
        {"role": "user", "content": "List the files."},
        {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "shell", "arguments": '{"command": "ls -1"}'}}]},
        {"role": "tool", "content": "a\nb"},
        {"role": "assistant", "content": "Listed."},
    ]})
    assert pairs.trajectory_pair(conversation) == {"text": "List the files.", "code": "ls -1", "source": "trajectories"}
