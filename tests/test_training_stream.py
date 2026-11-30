"""Corpus traversal and interrupted-training regressions."""
import json

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import torch

from nanopipe.core import data_dir, fixture, checkpoint_dir
from nanopipe.stages.stream import TextStream, TokenStream
from nanopipe.stages import pretrain


def corpus(monkeypatch, tmp_path, profile="tiny"):
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    directory = data_dir(profile)
    directory.mkdir(parents=True)
    # Manifest order deliberately differs from lexical order. Each shard is
    # larger than the old eight-batch window, so a capped reader cannot pass.
    names = ["z.parquet", "a.parquet", "m.parquet"]
    for index, name in enumerate(names):
        rows = [" ".join(map(str, range(index * 100 + row * 10, index * 100 + (row + 1) * 10)))
                for row in range(10)]
        pq.write_table(pa.table({"text": rows}), directory / name, row_group_size=3)
    (directory / "manifest.json").write_text(json.dumps({"shards": names}))


def encode(text):
    return list(map(int, text.split())), None


def test_training_steps_cross_every_shard_before_wrapping(monkeypatch, tmp_path):
    corpus(monkeypatch, tmp_path)
    stream = TokenStream(TextStream("tiny"), encode)
    seen = []
    for _ in range(25):
        x, y = stream.batch(3, 4)
        seen.extend(x.flatten().tolist())
        assert y.flatten().tolist() == [(t + 1) % 300 for t in x.flatten().tolist()]
    assert seen == list(range(300))
    assert stream.texts.epochs == 1  # one-token lookahead begins the next epoch
    assert stream.batch(3, 1)[0].flatten().tolist() == [0, 1, 2]


def test_cursor_restore_across_row_groups_shards_and_epochs(monkeypatch, tmp_path):
    corpus(monkeypatch, tmp_path)
    stream = TokenStream(TextStream("tiny"), encode)
    for _ in range(80):
        stream.batch(4, 1)
        state = stream.state_dict()
        restored = TokenStream(TextStream("tiny", state["texts"]), encode, state)
        expected = stream.batch(3, 2)
        actual = restored.batch(3, 2)
        assert all(torch.equal(a, b) for a, b in zip(expected, actual))
        assert restored.state_dict() == stream.state_dict()
        assert len(state["ids"]) <= 10


def test_pretrain_resume_matches_uninterrupted(monkeypatch, tmp_path):
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    monkeypatch.setenv("PRETRAIN_CKPT_EVERY", "2")
    torch.set_num_threads(1)
    fixture("tiny")
    pretrain.train("tiny")
    path = checkpoint_dir("pretrain", "tiny").parent / ".resume" / "training.pt"
    assert sorted(p.name for p in checkpoint_dir("pretrain", "tiny").iterdir()) == ["meta_000000.json", "model_000000.pt"]
    expected = torch.load(path, weights_only=False)
    # Rebuild identical inputs and initialization, then fail AFTER a durable save.
    fixture("tiny")
    path.unlink()
    save = pretrain._save_progress

    def interrupted(path, payload):
        save(path, payload)
        if payload["step"] == 4:
            raise RuntimeError("simulated interruption")

    monkeypatch.setattr(pretrain, "_save_progress", interrupted)
    with pytest.raises(RuntimeError, match="simulated interruption"):
        pretrain.train("tiny")
    partial = torch.load(path, weights_only=False)
    assert partial["step"] == 4
    assert not (path.parent.parent / "DONE").exists()
    monkeypatch.setattr(pretrain, "_save_progress", save)
    # A killed final export must not prevent recovery from the atomic checkpoint.
    (path.parent / "model_000000.pt").write_bytes(b"interrupted export")
    pretrain.train("tiny")
    actual = torch.load(path, weights_only=False)
    assert actual["step"] == expected["step"] == 8
    assert actual["data"] == expected["data"]
    for name, tensor in expected["model"].items():
        torch.testing.assert_close(actual["model"][name], tensor, rtol=0, atol=0)
    for optimizer in ("muon", "adamw"):
        for parameter, state in expected[optimizer]["state"].items():
            for key, value in state.items():
                torch.testing.assert_close(actual[optimizer]["state"][parameter][key], value, rtol=0, atol=0)
    # A completed rerun must not train the same steps again.
    pretrain.train("tiny")
    assert torch.load(path, weights_only=False)["step"] == 8
    shard = data_dir("tiny") / "shard_00001.parquet"
    pq.write_table(pa.table({"text": ["changed input"]}), shard)
    with pytest.raises(pretrain.UsageError, match="inputs changed"):
        pretrain.train("tiny")


@pytest.mark.parametrize("profile", ["tiny", "smoke"])
def test_pretrain_run_uses_all_manifest_shards(monkeypatch, tmp_path, profile):
    from types import SimpleNamespace
    from nanopipe.core import tokenizer_dir
    corpus(monkeypatch, tmp_path, profile)
    tokenizer_dir(profile).mkdir(parents=True)
    (tokenizer_dir(profile) / "tokenizer.pkl").write_bytes(b"test tokenizer identity")
    seen = []

    class Model(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.transformer = torch.nn.Module()
            self.transformer.h = torch.nn.Linear(2, 2)
            self.config = SimpleNamespace(sequence_len=3)

        def forward(self, x, y):
            if torch.is_grad_enabled():
                seen.extend(x.flatten().tolist())
            return sum(p.square().sum() for p in self.parameters())

    monkeypatch.setattr(pretrain, "_model", lambda *args: (
        Model(), SimpleNamespace(encode=lambda text: encode(text)[0]), {}))
    monkeypatch.setattr(pretrain, "profile_values", lambda _: {
        "SEQ_LEN": "3", "BATCH_SIZE": "4", "STEPS": "25", "SEED": "42", "DEVICE": "cpu"})
    monkeypatch.setattr(pretrain, "save_checkpoint", lambda *args: None)
    metrics = pretrain.train(profile)
    assert seen == list(range(300))
    if profile == "tiny":
        assert "epochs" not in metrics
    else:
        assert metrics["epochs"] == 1


def test_document_windows_preserve_long_document_tails(monkeypatch, tmp_path):
    corpus(monkeypatch, tmp_path)
    stream = TokenStream(TextStream("tiny"), encode)
    seen_targets = []
    while stream.texts.position < 30 or stream.offset < len(stream.ids):
        ids, _ = stream.document_window(4)
        seen_targets.extend(ids[1:])
    assert seen_targets == [i for i in range(300) if i % 10 != 0]
    assert stream.texts.epochs == 0


def test_failed_checkpoint_write_preserves_last_complete_checkpoint(monkeypatch, tmp_path):
    path = tmp_path / "training.pt"
    pretrain._save_progress(path, {"step": 2})

    def fail(payload, handle):
        handle.write(b"partial checkpoint")
        raise OSError("simulated disk failure")

    monkeypatch.setattr(torch, "save", fail)
    with pytest.raises(OSError, match="simulated disk failure"):
        pretrain._save_progress(path, {"step": 4})
    assert torch.load(path, weights_only=False) == {"step": 2}


def test_stream_rejects_empty_manifest_and_empty_token_corpus(monkeypatch, tmp_path):
    corpus(monkeypatch, tmp_path)
    with pytest.raises(pretrain.UsageError, match="no encoded tokens"):
        TokenStream(TextStream("tiny"), lambda _: ([], None)).batch(4, 1)
    (data_dir("tiny") / "manifest.json").write_text('{}')
    with pytest.raises(pretrain.UsageError, match="no shards"):
        TextStream("tiny")


@pytest.mark.parametrize("stage_name", ["midtrain", "longctx"])
def test_continuation_stages_advance_through_shards(monkeypatch, tmp_path, stage_name):
    from types import SimpleNamespace
    from nanopipe import core
    from nanopipe.stages import midtrain, longctx

    corpus(monkeypatch, tmp_path)
    seen = []

    class Model(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.weight = torch.nn.Parameter(torch.ones(2))
            self.config = SimpleNamespace(n_embd=48, sequence_len=3)

        def forward(self, x, y):
            seen.extend(t for t in x.flatten().tolist() if t != 999)
            return self.weight.square().sum()

    class Tokenizer:
        def get_bos_token_id(self):
            return 999

        def encode(self, text, prepend=None):
            return ([] if prepend is None else [prepend]) + encode(text)[0]

        def render_conversation(self, conversation):
            content = conversation["messages"][-1]["content"]
            if isinstance(content, list):
                content = content[-1]["text"]
            return self.encode(content, prepend=999), None

    stage = {"midtrain": midtrain, "longctx": longctx}[stage_name]
    monkeypatch.setattr(core, "profile_values", lambda _: {
        "SEQ_LEN": "3", "BATCH_SIZE": "4", "STEPS": "90", "DEVICE": "cpu"})
    monkeypatch.setattr(stage, "load_checkpoint", lambda *args: (
        Model(), Tokenizer(), {"model_config": {"sequence_len": 3}}))
    monkeypatch.setattr(stage, "save_checkpoint", lambda *args: None)
    monkeypatch.setattr(stage, "eval_nll_acc", lambda *args: (1.0, 0.0))
    if stage_name == "longctx":
        monkeypatch.setattr(stage, "extend_context", lambda *args: None)
        monkeypatch.setattr(stage, "run_retrieval_probe", lambda *args: [{"acc": 0.0, "nll": 1.0}])
    stage.run("tiny", 42)
    # Midtrain deliberately reserves the final 10% for its held-out probe.
    # Longctx supervises the last token of each doc as a target, not an input.
    expected = list(range(270)) if stage_name == "midtrain" else [i for i in range(300) if i % 10 != 9]
    assert seen[:len(expected)] == expected


def test_document_windows_never_feed_a_single_position(monkeypatch, tmp_path):
    # S758 P1 cloud run (2026-11-30): longctx died with nanochat's "Training forward pass should have T > 1"
    # when a document tail of exactly two tokens became a window (input ids[:-1] is one token long).
    # With 10-token documents and windows of 5, every document ends in such a tail.
    corpus(monkeypatch, tmp_path)
    stream = TokenStream(TextStream("tiny"), encode)
    lengths, targets = [], []
    while stream.texts.position < 30 or stream.offset < len(stream.ids):
        ids, _ = stream.document_window(5)
        lengths.append(len(ids))
        targets.extend(ids[1:])
    assert min(lengths) >= 3
    assert targets == [i for i in range(300) if i % 10 != 0]       # every target once: none lost, none repeated
