"""Tiny CPU stage gates and the licensed source boundary."""
import hashlib
import json

import pyarrow as pa
import pyarrow.parquet as pq

from nanopipe.core import fixture, run_stage
from nanopipe.data import sources
from nanopipe.data.minhash import MinHash


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_tiny_data_and_tokenizer(tmp_path, monkeypatch):
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    fixture("tiny")
    data = tmp_path / "data/tiny"
    eval_run = tmp_path / "runs/tiny/00-eval"
    heldout = "this unique sentence contains exactly thirteen separate words for our contamination reference sample"
    (eval_run / "decontamination.json").write_text(json.dumps({"texts": [heldout]}))
    manifest_path = data / "manifest.json"
    inputs = json.loads(manifest_path.read_text())
    inputs["shards"].append("more.parquet")
    pq.write_table(pa.table({"text": ["prefix " + heldout.upper() + " suffix"]}), data / "more.parquet")
    manifest_path.write_text(json.dumps(inputs))

    snapshots = []
    for _ in range(2):
        assert run_stage("data", "tiny", 42) == 0
        assert run_stage("tokenizer", "tiny", 42) == 0
        manifest = json.loads(manifest_path.read_text())
        for name in manifest["shards"]:
            assert digest(data / name) == manifest["sha256"][name]
        card = json.loads((data / "data-card.json").read_text())
        counts = card["counts"]
        assert counts["exact_duplicates"] == 60 and counts["decontaminated"] == 1
        assert counts["rows"] == 7
        assert card["sources"][sources.DOMAIN]["rows"] == 3
        output = tmp_path / "tokenizer/tiny/tokenizer.pkl"
        tok_metrics = json.loads((tmp_path / "runs/tiny/02-tokenizer/metrics.json").read_text())["metrics"]
        assert tok_metrics["bytes_per_token"] == tok_metrics["eval_bytes"] / tok_metrics["eval_tokens"]
        assert tok_metrics["eval_rows"] + tok_metrics["train_rows"] == counts["rows"]
        snapshots.append((digest(manifest_path), digest(data / "data-card.json"), digest(output), tok_metrics))
    assert snapshots[0] == snapshots[1]
    manifest_path.unlink()
    assert run_stage("tokenizer", "tiny") == 2
    assert not (tmp_path / "runs/tiny/02-tokenizer/DONE").exists()
    assert run_stage("data", "tiny") == 0
    assert manifest_path.is_file()


def test_near_duplicate():
    index = MinHash(4)
    base = [f"word{i}" for i in range(120)]
    assert not index.duplicate(base)
    assert index.duplicate([*base[:-1], "changed"])
    assert not index.duplicate(["other", "short", "document"])


def test_smoke_source_filter(tmp_path, monkeypatch):
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    cache = tmp_path / "sources" / sources.CODE / sources.PINS[sources.CODE]
    cache.mkdir(parents=True)
    base = dict(repo_name="project", revision_id="commit", path="sample", blob_id="blob",
                content="return example")
    rows = [dict(base, detected_licenses=licenses) for licenses in
            [["MIT"], ["Apache-2.0", "GPL-2.0"], []]]
    pq.write_table(pa.Table.from_pylist(rows), cache / "part.parquet")

    def mock_hub(repo, path, columns, license_tag):
        assert "train" in path
        if repo == sources.WEB:
            yield {"text": "small web sample"}
        else:
            yield {"question": "How many?", "answer": "Four."}

    monkeypatch.setattr(sources, "hub_rows", mock_hub)
    code = [row for row in sources.training_rows("smoke", {}) if row[0] == sources.CODE]
    assert [row[1] for row in code] == ["return example", None, None]
    assert code[0][2]["licenses"] == ["MIT"]
    assert code[0][2]["revision_id"] == "commit"
