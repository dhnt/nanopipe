"""Tiny CPU stage gates and the licensed source boundary."""
import hashlib
import json

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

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


def _checkout(root, name, files):
    """A fake pinned checkout of one cleared repository."""
    from nanopipe.source import CODE_REPOS
    repo = root / name
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    (repo / ".git").mkdir(exist_ok=True)
    (repo / ".git/HEAD").write_text(CODE_REPOS[name][1] + "\n")
    return repo


def _prose(tag, n=40):
    return " ".join(f"{tag}{i}" for i in range(n))


def test_cleared_repos_are_pinned_filtered_and_interleaved(tmp_path, monkeypatch):
    from nanopipe import source
    monkeypatch.setattr(source, "SOURCE", tmp_path / "nanochat")
    _checkout(tmp_path, "trl", {"a.py": "x = 1", "vendor/dep.py": "skip", "docs/readme.md": "skip", "b.py": "y = 2"})
    _checkout(tmp_path, "llama.cpp", {"src/main.cpp": "int main(){}", "third_party/json.hpp": "skip"})
    monkeypatch.setattr(sources, "hub_rows", lambda *a: iter(()))
    values = {"DATA_CODE_SOURCE": "cleared-repos", "DATA_CODE_REPOS": "trl,llama.cpp"}
    rows = [row for row in sources.training_rows("pass1", values) if row[2].get("blob_id")]
    assert [(r[0], r[2]["path"]) for r in rows] == [
        ("huggingface/trl", "a.py"), ("ggml-org/llama.cpp", "src/main.cpp"), ("huggingface/trl", "b.py")]
    assert rows[0][2] == {"repo_name": "huggingface/trl", "revision_id": sources.PINS["huggingface/trl"],
                          "path": "a.py", "blob_id": "git:a.py", "licenses": ["Apache-2.0"]}
    assert rows[1][2]["licenses"] == ["MIT"] and sources.LICENSES["ggml-org/llama.cpp"] == "MIT"
    # A checkout that is missing, or not at its pin, is refused rather than read.
    (tmp_path / "trl/.git/HEAD").write_text("0" * 40 + "\n")
    for bad in ("trl", "verl", "not-cleared"):
        with pytest.raises(sources.UsageError, match="cleared-repos"):
            list(sources.training_rows("pass1", dict(values, DATA_CODE_REPOS=bad)))


def test_code_budget_shortfall_goes_to_web_and_math(tmp_path, monkeypatch):
    from nanopipe import source
    monkeypatch.setattr(source, "SOURCE", tmp_path / "nanochat")
    _checkout(tmp_path, "trl", {f"f{i}.py": f"v = {i}" for i in range(3)})

    def hub(repo, path, columns, tag):
        for i in range(1000):
            yield {"text": f"web {i}"} if repo == sources.WEB else {"question": f"q{i}", "answer": "a"}

    monkeypatch.setattr(sources, "hub_rows", hub)
    values = {"DATA_CODE_SOURCE": "cleared-repos", "DATA_CODE_REPOS": "trl", "DATA_CODE_ROWS": "20",
              "DATA_WEB_ROWS": "30", "DATA_MATH_ROWS": "10"}

    def counts(extra):
        rows = list(sources.training_rows("pass1", dict(values, **extra)))
        return [sum(r[0] == s for r in rows) for s in ("huggingface/trl", sources.WEB, sources.MATH)]

    assert counts({}) == [3, 30, 10]                                 # unset: the smoke behaviour, a cap only
    assert counts({"DATA_CODE_MAX_EPOCHS": "4"}) == [3, 36, 12]       # 20 - 3x4 = 8 rows move, 3:1
    assert counts({"DATA_CODE_MAX_EPOCHS": "8"}) == [3, 30, 10]       # 3x8 covers the budget
    with pytest.raises(sources.UsageError, match="DATA_CODE_MAX_EPOCHS"):
        counts({"DATA_CODE_MAX_EPOCHS": "0"})


def test_data_stage_repeats_cleared_code_up_to_the_epoch_cap(tmp_path, monkeypatch):
    from nanopipe import source
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(source, "SOURCE", tmp_path / "nanochat")
    _checkout(tmp_path, "trl", {f"f{i}.py": _prose(f"code{i}x") for i in range(3)})
    _checkout(tmp_path, "bashy", {"cmd/main.go": _prose("gofile")})

    def hub(repo, path, columns, tag):
        for i in range(1000):
            yield {"text": _prose(f"web{i}x")} if repo == sources.WEB else {"question": _prose(f"math{i}x"), "answer": "a"}

    monkeypatch.setattr(sources, "hub_rows", hub)
    for key, value in {"DEVICE": "cpu", "DATA_CODE_REPOS": "trl,bashy", "DATA_CODE_MAX_EPOCHS": "3",
                       "DATA_CODE_ROWS": "10", "DATA_WEB_ROWS": "6", "DATA_MATH_ROWS": "2", "DATA_SHARD_ROWS": "64"}.items():
        monkeypatch.setenv(key, value)
    assert run_stage("data", "smoke", 42) == 0
    data = tmp_path / "home/data/smoke"
    metrics = json.loads((tmp_path / "home/runs/smoke/01-data/metrics.json").read_text())["metrics"]
    # 4 unique files, budget 10, cap 3 passes: 4 + 4 + 2 code rows; none of the budget is left to move.
    assert (metrics["code_unique_rows"], metrics["code_repeated_rows"], metrics["code_max_epochs"]) == (4, 6, 3)
    manifest = json.loads((data / "manifest.json").read_text())
    trl = manifest["sources"]["huggingface/trl"]
    assert trl["revision"] == sources.PINS["huggingface/trl"] and trl["license"] == "Apache-2.0"
    assert trl["url"] == "https://github.com/huggingface/trl"
    rows = [r for name in manifest["shards"] for r in sources.parquet_rows(data / name)]
    code = [json.loads(r["provenance"]) for r in rows if "blob_id" in r["provenance"]]
    assert len(code) == 10 and sorted(p.get("epoch", 1) for p in code) == [1] * 4 + [2] * 4 + [3] * 2
    assert sum(r["source"] == sources.WEB for r in rows) == 6
    # With the cap at one pass the unfilled budget (10 - 4) goes to web and math instead.
    monkeypatch.setenv("DATA_CODE_MAX_EPOCHS", "1")
    assert run_stage("data", "smoke", 42) == 0
    metrics = json.loads((tmp_path / "home/runs/smoke/01-data/metrics.json").read_text())["metrics"]
    assert (metrics["code_unique_rows"], metrics["code_repeated_rows"]) == (4, 0)
    rows = [r for name in json.loads((data / "manifest.json").read_text())["shards"] for r in sources.parquet_rows(data / name)]
    assert sum(r["source"] == sources.WEB for r in rows) == 6 + 4 and sum(r["source"] == sources.MATH for r in rows) == 2 + 2


def test_pass1_profile_is_about_150m_parameters_and_3b_tokens():
    from nanopipe.core import profile_values
    from nanopipe.source import CODE_REPOS
    values = profile_values("pass1")
    tokens = int(values["PRETRAIN_STEPS"]) * int(values["PRETRAIN_MICRO_BATCH"]) * int(values["SEQ_LEN"])
    assert 2.9e9 < tokens < 3.1e9
    assert values["DATA_CODE_SOURCE"] == "cleared-repos" and values["DATA_CODE_MAX_EPOCHS"] == "4"
    assert set(values["DATA_CODE_REPOS"].split(",")) == set(CODE_REPOS) and len(CODE_REPOS) == 8
    assert set(values["EVAL_GENERAL"].split(",")) == {"core", "gsm8k", "humaneval", "mbpp"}
    torch = pytest.importorskip("torch")
    from nanopipe.core import ensure_source
    try:
        ensure_source()
    except RuntimeError:
        pytest.skip("nanochat source not fetched")
    from nanochat.gpt import GPT, GPTConfig
    heads = int(values["MODEL_HEADS"])
    with torch.device("meta"):
        model = GPT(GPTConfig(sequence_len=int(values["SEQ_LEN"]), vocab_size=int(values["TOKENIZER_VOCAB"]),
                              n_layer=int(values["DEPTH"]), n_head=heads, n_kv_head=heads,
                              n_embd=int(values["MODEL_WIDTH"]), window_pattern="L"))
    assert 140e6 < sum(p.numel() for p in model.parameters()) < 160e6
