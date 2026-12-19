"""K4: INIT_FROM=hf:<repo>@<sha>. Offline: the Hub is mocked and the model is built from a config."""
import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from nanopipe import hf
from nanopipe.core import UsageError

ROOT = Path(__file__).resolve().parents[1]
SHA = "c1899de289a04d12100db370d81485cdf75e47ca"
SPEC = f"hf:Qwen/Qwen3-0.6B@{SHA}"


class NoNetwork:
    def model_info(self, *args, **kwargs):
        raise AssertionError("an unpinned spec must be refused before any Hub call")


class FakeApi:
    def __init__(self, licence=None, tags=(), sha=SHA):
        self.info = SimpleNamespace(sha=sha, tags=list(tags),
                                    card_data=None if licence is None else {"license": licence})

    def model_info(self, repo, revision=None):
        return self.info


def test_parse_pinned_spec():
    assert hf.parse_spec(SPEC) == hf.HfSpec("Qwen/Qwen3-0.6B", SHA)
    assert str(hf.parse_spec(SPEC)) == SPEC


@pytest.mark.parametrize("spec, reason", [
    ("hf:Qwen/Qwen3-0.6B", "unpinned"),
    ("hf:Qwen/Qwen3-0.6B@", "40-hex"),
    ("hf:Qwen/Qwen3-0.6B@main", "40-hex"),
    ("hf:Qwen/Qwen3-0.6B@c1899de", "40-hex"),
    (f"hf:Qwen/Qwen3-0.6B@{SHA.upper()}", "40-hex"),
    (f"hf:Qwen3-0.6B@{SHA}", "unpinned"),
])
def test_unpinned_spec_refused_before_network(tmp_path, spec, reason):
    with pytest.raises(UsageError, match=reason):
        hf.fetch(spec, tmp_path, api=NoNetwork(), download=lambda **_: pytest.fail("downloaded"))
    assert not (tmp_path / hf.PROVENANCE).exists()


@pytest.mark.parametrize("api", [FakeApi("apache-2.0"), FakeApi("MIT"), FakeApi(tags=["license:bsd-3-clause"]),
                                 FakeApi(["apache-2.0", "mit"])])
def test_permissive_licence_allowed(api):
    assert hf.check_licence(hf.parse_spec(SPEC), api=api)


@pytest.mark.parametrize("api, reason", [
    (FakeApi("llama3.1"), "not permissive"),
    (FakeApi("other"), "not permissive"),
    (FakeApi("cc-by-nc-4.0"), "not permissive"),
    (FakeApi(["apache-2.0", "gpl-3.0"]), "not permissive"),
    (FakeApi(), "no licence"),
    (FakeApi(tags=["text-generation"]), "no licence"),
    (FakeApi("apache-2.0", sha="0" * 40), "resolved the revision"),
])
def test_licence_refusals(tmp_path, api, reason):
    with pytest.raises(UsageError, match=reason):
        hf.fetch(SPEC, tmp_path, api=api, download=lambda **_: pytest.fail("downloaded"))
    assert not (tmp_path / hf.PROVENANCE).exists()


def test_fetch_pins_revision_and_records_provenance(tmp_path, monkeypatch):
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path / "home"))
    calls = []

    def download(**kwargs):
        calls.append(kwargs)
        return str(tmp_path / "snapshot")

    local = hf.fetch(SPEC, tmp_path / "stage", api=FakeApi("apache-2.0"), download=download)
    assert local == tmp_path / "snapshot"
    assert calls[0]["repo_id"] == "Qwen/Qwen3-0.6B" and calls[0]["revision"] == SHA
    assert calls[0]["cache_dir"] == str(tmp_path / "home" / "hub")
    record = json.loads((tmp_path / "stage" / hf.PROVENANCE).read_text())
    assert {k: record[k] for k in ("repo", "revision", "licence", "source")} == {
        "repo": "Qwen/Qwen3-0.6B", "revision": SHA, "licence": "apache-2.0", "source": SPEC}
    assert record["fetched"]


def tiny_qwen3(directory: Path) -> None:
    """A random two-layer Qwen3 with a word-level tokenizer, saved like a Hub snapshot."""
    pytest.importorskip("transformers", reason="transformers is not installed (optional extra `hf`)")
    import torch
    from tokenizers import Tokenizer, models, pre_tokenizers
    from transformers import PreTrainedTokenizerFast, Qwen3Config, Qwen3ForCausalLM

    words = ["<pad>", "<unk>", "yes", "no", "is", "the", "answer", "right", "?"]
    raw = Tokenizer(models.WordLevel({w: i for i, w in enumerate(words)}, unk_token="<unk>"))
    raw.pre_tokenizer = pre_tokenizers.WhitespaceSplit()
    PreTrainedTokenizerFast(tokenizer_object=raw, pad_token="<pad>", unk_token="<unk>").save_pretrained(directory)
    torch.manual_seed(0)
    config = Qwen3Config(vocab_size=len(words), hidden_size=32, intermediate_size=64, num_hidden_layers=2,
                         num_attention_heads=2, num_key_value_heads=1, head_dim=16, max_position_embeddings=64)
    Qwen3ForCausalLM(config).save_pretrained(directory)


def test_hf_backbone_through_load_backbone(tmp_path, monkeypatch):
    snapshot = tmp_path / "snapshot"
    tiny_qwen3(snapshot)
    import huggingface_hub
    import torch
    from nanopipe.rm.model import encode_batch

    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(huggingface_hub, "HfApi", lambda: FakeApi("apache-2.0"))
    monkeypatch.setattr(huggingface_hub, "snapshot_download", lambda **kwargs: str(snapshot))
    backbone = hf.load_backbone(SPEC, "tiny", "cpu", record_dir=tmp_path / "stage")
    assert isinstance(backbone, hf.HfBackbone)
    assert backbone.hidden_size == 32 and backbone.device.type == "cpu"
    texts = [backbone.encode("is the answer right ?"), backbone.encode("yes")]
    assert texts[1] == [2]
    ids, mask = encode_batch(texts, 16, backbone.device, pad_id=backbone.pad_id)
    with torch.no_grad():
        hidden = backbone.hidden_states(ids, mask)
    assert tuple(hidden.shape) == (2, 5, 32)
    assert json.loads((tmp_path / "stage" / hf.PROVENANCE).read_text())["revision"] == SHA


def test_nanochat_backbone_through_load_backbone(tmp_path, monkeypatch):
    import torch
    from nanopipe.rm.model import encode_batch

    home = tmp_path / "home"
    env = dict(os.environ, NANOPIPE_HOME=str(home), BASHY_HINTS="off")
    assert subprocess.run([str(ROOT / "nanopipe"), "fixture", "--profile", "tiny"], cwd=ROOT, env=env,
                          capture_output=True).returncode == 0
    monkeypatch.setenv("NANOPIPE_HOME", str(home))
    backbone = hf.load_backbone(home / "runs/tiny/03-pretrain", "tiny", "cpu")
    assert isinstance(backbone, hf.NanochatBackbone) and backbone.hidden_size == 48
    ids, mask = encode_batch([backbone.encode("a short line"), backbone.encode("x")], 16, backbone.device)
    with torch.no_grad():
        hidden = backbone.hidden_states(ids, mask)
    assert tuple(hidden.shape) == (2, ids.shape[1], 48)


def cli(home, *args, **overrides):
    env = dict(os.environ, NANOPIPE_HOME=str(home), BASHY_HINTS="off", **overrides)
    return subprocess.run([str(ROOT / "nanopipe"), *args], cwd=ROOT, env=env, capture_output=True, text=True)


def test_pipeline_refuses_hf_init_for_sft(tmp_path):
    message = "sft: INIT_FROM=hf: is refused for stage sft; only decide accepts an external base model yet"
    for args in (("stages",), ("run", "sft", "--profile", "tiny")):
        result = cli(tmp_path, *args, STAGES="sft", INIT_FROM=SPEC)
        assert result.returncode == 2 and message in result.stderr, result.stderr


@pytest.mark.parametrize("source", [SPEC, "local:model snapshot"])
def test_pipeline_hf_init_is_registry_driven(tmp_path, source):
    """A stage that sets accepts_external_init gets the spec as its input, with no local-run checks."""
    registry = json.loads((ROOT / "stages/stages.yaml").read_text())
    stub = tmp_path / "stage.bsh"
    stub.write_text('#!/usr/bin/env -S bashy --bashsharp\nprintf "%s\\n" "$NANOPIPE_RESOLVED_INPUT" > "$RESULT_FILE"\n')
    for stage in registry["stages"]:
        if stage["name"] == "sft":
            stage["accepts_external_init"] = True
            stage["implementations"]["default"] = str(stub)
    path = tmp_path / "registry.yaml"
    path.write_text(json.dumps(registry))
    result = cli(tmp_path / "home", "run", "sft", "--profile", "tiny", STAGES="sft", INIT_FROM=source,
                 NANOPIPE_STAGE_REGISTRY=str(path), RESULT_FILE=str(tmp_path / "resolved"))
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "resolved").read_text().strip() == (SPEC if source == SPEC else f"local:{ROOT}/model snapshot")


@pytest.mark.parametrize("kind", ["bundle", "mirror", "local"])
def test_offline_model_sources(tmp_path, monkeypatch, kind):
    from nanopipe.stages.decide import _source_record

    monkeypatch.setenv("NANOPIPE_OFFLINE", "1")
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    monkeypatch.setenv("NANOPIPE_MODEL_MIRROR", str(tmp_path / "mirror"))
    monkeypatch.setattr(hf, "fetch", lambda *args: pytest.fail("Hub fetch attempted"))
    monkeypatch.setattr(hf.HfBackbone, "from_directory", lambda directory, device: directory)
    directory = tmp_path / ("mirror" if kind == "mirror" else "models") / "Qwen/Qwen3-0.6B" / SHA
    directory.mkdir(parents=True)
    record = {"source": SPEC, "repo": "Qwen/Qwen3-0.6B", "revision": SHA, "licence": "apache-2.0",
              "fetched": "2026-01-01"}
    (directory / hf.PROVENANCE).write_text(json.dumps(record))
    source = f"local:{directory}" if kind == "local" else SPEC
    stage = tmp_path / "stage"
    assert hf.load_backbone(source, "tiny", record_dir=stage) == directory.resolve()
    assert json.loads((stage / hf.PROVENANCE).read_text()) == record
    assert _source_record(source, stage)["licence"] == record["licence"]


def test_offline_model_refusals(tmp_path, monkeypatch):
    from nanopipe.offline import OfflineError

    monkeypatch.setenv("NANOPIPE_OFFLINE", "1")
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    monkeypatch.delenv("NANOPIPE_MODEL_MIRROR", raising=False)
    monkeypatch.setattr(hf, "fetch", lambda *args: pytest.fail("Hub fetch attempted"))
    stage = tmp_path / "stage"
    with pytest.raises(OfflineError, match="Qwen"):
        hf.resolve(SPEC, stage)
    for invalid in (f"hf:Qwen/..@{SHA}", "local:", "local:../model"):
        with pytest.raises(UsageError):
            hf.resolve(invalid, stage)
    directory = tmp_path / "models/Qwen/Qwen3-0.6B" / SHA
    directory.mkdir(parents=True)
    with pytest.raises(UsageError, match="missing local licence"):
        hf.resolve(SPEC, stage)
    record = {"repo": "Qwen/Qwen3-0.6B", "revision": SHA, "licence": "mit"}
    for change in ({"revision": "0"*40}, {"repo": "other"}, {"licence": "mit,gpl-3.0"}):
        (directory / hf.PROVENANCE).write_text(json.dumps({**record, **change}))
        with pytest.raises(UsageError):
            hf.resolve(SPEC, stage)
    assert not stage.exists()


def test_mirror_path_cannot_escape(tmp_path, monkeypatch):
    if os.name == "nt":
        pytest.skip("directory symlinks require Windows privileges")
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    (tmp_path / "models").mkdir()
    (tmp_path / "models/Qwen").symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(UsageError, match="escapes model mirror"):
        hf.resolve(SPEC, tmp_path / "stage")
