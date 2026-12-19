import pytest
from nanopipe import core, lineage, versions, promotion_gate


def stage(number):
    path = lineage.directory("tiny", number)
    (path / "ckpt").mkdir(parents=True)
    (path / "ckpt/model_000000.pt").touch()
    (path / "DONE").touch()
    state = lineage.read("tiny")
    state["versions"].append(dict(id=number, status="candidate" if number else "base",
                                  generations=[number], parent=state["champion"]))
    if not number:
        state.update(champion=0, tokenizer=lineage.tokenizer_digest("tiny"))
    lineage.write("tiny", state)


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    monkeypatch.setenv("INCR_KEEP", "2")
    monkeypatch.setattr(versions.ingest, "rows", lambda *a: [{"split": "heldout"}])
    folder = core.tokenizer_dir("tiny")
    folder.mkdir(parents=True)
    (folder / "tokenizer.pkl").touch()
    stage(0)
    stage(1)


def test_publish_reject_prune_and_rollback(prepared, monkeypatch):
    results = iter([True, False, True])
    monkeypatch.setattr(promotion_gate, "evaluate", lambda *a: dict(passed=next(results)))
    assert versions.change("tiny", "promote")["champion"] == 1
    stage(2)
    assert versions.change("tiny", "promote")["champion"] == 1
    with pytest.raises(core.UsageError):
        versions.change("tiny", "rollback", 2)
    assert versions.report("tiny")["versions"][2]["gate"]["passed"] is False
    stage(3)
    assert versions.change("tiny", "promote")["champion"] == 3
    assert not lineage.directory("tiny", 0).exists()
    assert versions.change("tiny", "rollback")["champion"] == 1
    with pytest.raises(core.UsageError):
        versions.change("tiny", "rollback", 0)


def test_incomplete_gate_does_not_publish(prepared, monkeypatch):
    before = versions.report("tiny")
    monkeypatch.setattr(promotion_gate, "evaluate", lambda *a: dict(passed=True, score=float("nan")))
    with pytest.raises(ValueError):
        versions.change("tiny", "promote")
    assert versions.report("tiny") == before
    monkeypatch.setattr(versions.ingest, "rows", lambda *a: [])
    with pytest.raises(core.UsageError):
        versions.change("tiny", "promote")
    assert versions.report("tiny") == before
