"""Replay and optimizer-state checks on a single CPU fixture."""
import pytest
import torch

from nanopipe import core
from nanopipe.increment_train import _mix, train


def test_replay_fraction():
    fresh = [{"id": i} for i in range(6)]
    history = [{"id": i} for i in range(10, 30)]
    values = {"INCR_REPLAY_RATIO": ".25"}
    mixed, n = _mix("tiny", 13, values, fresh, history)
    assert n == 2 and len(mixed) == len(fresh) + n
    assert (mixed, n) == _mix("tiny", 13, values, fresh, history)
    assert (mixed, n) != _mix("tiny", 14, values, fresh, history)
    assert all(row in mixed for row in fresh)
    assert _mix("tiny", 1, {"INCR_REPLAY_RATIO": 0}, fresh, [])[1] == 0
    for ratio in (1, -0.1, "nan"):
        with pytest.raises(core.UsageError, match="RATIO"):
            _mix("tiny", 1, {"INCR_REPLAY_RATIO": ratio}, fresh, history)
    with pytest.raises(core.UsageError, match="held-out"):
        _mix("tiny", 1, values, fresh, [{"split": "heldout"}])


def test_resume_across_sft_dpo_boundary(tmp_path, monkeypatch):
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    core.fixture("tiny")
    resume = tmp_path / "resume.pt"
    prompt = "Write a greeting."
    pair = dict(prompt=prompt, chosen=" Hello", rejected=" Goodbye", messages=[
        dict(role="user", content=prompt), dict(role="assistant", content=" Hello")])
    initial = core.stage_dir("sft", "tiny")
    values = core.profile_values("tiny")
    full, resumed = tmp_path / "full", tmp_path / "resumed"

    def run(output, seed=12):
        return train("tiny", seed, "cpu", values, initial, output, [pair], [], resume)

    expected = run(full)
    assert expected["replay_rows"] == 1 and expected["dpo_steps"] == 1
    with monkeypatch.context() as patch:
        patch.setattr(core, "progress", lambda step, *a, **kw: "pause" if step == 2 else None)
        with pytest.raises(core.StageControl) as pause:
            run(resumed)
        assert pause.value.code == 75 and resume.is_file() and not resumed.exists()
    with pytest.raises(core.UsageError, match="resume inputs changed"):
        run(resumed, 13)
    assert run(resumed) == expected
    assert resume.is_file()  # the caller owns cleanup after publishing
    resume.unlink()
    pair.update(chosen=" equal" * 100 + " A", rejected=" equal" * 100 + " B")
    with pytest.raises(core.UsageError, match="indistinguishable"):
        run(tmp_path / "invalid")

    def weights(folder):
        return torch.load(folder / "ckpt/model_000000.pt", weights_only=True)

    before, after, again = map(weights, [initial, full, resumed])
    assert any(not torch.equal(before[k], after[k]) for k in after)
    assert all(torch.equal(after[k], again[k]) for k in after)
