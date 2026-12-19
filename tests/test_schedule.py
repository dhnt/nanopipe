import json

from nanopipe import schedule


def test_tick_waits_for_both_splits_and_respects_pause(tmp_path, monkeypatch):
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    started = []
    monkeypatch.setattr(schedule.control, "start", lambda *args: started.append(args))
    assert schedule.tick("tiny", inbox)["skipped"] == "no new generations"
    row = dict(prompt="Name a dry spice", answer="Paprika", licence="MIT")
    (inbox / "train.jsonl").write_text(json.dumps(row))
    assert "waiting" in schedule.tick("tiny", inbox)["skipped"]
    row.update(split="heldout", prompt="Name a green fruit", answer="Kiwi")
    (inbox / "recent.jsonl").write_text(json.dumps(row))
    assert "increment" in schedule.tick("tiny", inbox)
    assert started[0][1:] == ("tiny", "increment", False, ["increment"])
    for status in ("paused", "failed", "running", "stopped"):
        monkeypatch.setattr(schedule.control, "state", lambda *a: status)
        assert status in schedule.tick("tiny", inbox)["skipped"]
    assert len(started) == 1
