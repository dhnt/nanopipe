import pytest

from nanopipe import core, lineage
from nanopipe.stages.increment import plan


def test_resume_preserves_scope_and_rejections_stay_out():
    job = dict(id=2, parent=0, generations=[2], seed=42)
    state = dict(champion=0, versions=[dict(generations=[], status="base"),
                                       dict(generations=[1], status="rejected")], training=job)
    assert plan(state, [1, 2, 3]) == job
    state["training"] = None
    assert plan(state, [1]) is None
    assert plan(state, [1, 2, 3])["generations"] == [2, 3]
    state["versions"][-1]["status"] = "candidate"
    with pytest.raises(core.UsageError, match="pending"):
        plan(state, [1, 2])


def test_preserve_base_and_detect_replaced_tokenizer(tmp_path, monkeypatch):
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    monkeypatch.setenv("INCR_BASE", str(tmp_path))
    (tmp_path / "DONE").touch()
    (tmp_path / "ckpt").mkdir()
    model = tmp_path / "ckpt/model_000000.pt"
    model.write_bytes(b"original")
    token = core.tokenizer_dir("tiny") / "tokenizer.pkl"
    token.parent.mkdir(parents=True)
    token.write_bytes(b"tokenizer")
    with lineage.writer("tiny") as state:
        lineage.initialize("tiny", state)
        with pytest.raises(core.UsageError, match="another version"):
            with lineage.writer("tiny"):
                pass
    model.write_bytes(b"changed")
    assert (lineage.directory("tiny", 0) / "ckpt" / model.name).read_bytes() == b"original"
    token.write_bytes(b"other")
    with pytest.raises(core.UsageError, match="tokenizer"):
        lineage.initialize("tiny", lineage.read("tiny"))
