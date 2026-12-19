"""Bundle format, integrity, transport and offline invocation checks."""
from pathlib import Path

import pytest

from nanopipe import bundle, source


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    checkout = tmp_path / "source"
    monkeypatch.setattr(source, "SOURCE", checkout)
    (checkout / ".git").mkdir(parents=True)
    (checkout / ".git/HEAD").write_text(source.PIN)
    (checkout / ".git/config").write_text("not portable")
    (checkout / "nanochat").mkdir()
    (checkout / "nanochat/gpt.py").write_text("# test")
    cache = tmp_path / "cache"
    (cache / "wheels-v7").mkdir(parents=True)
    (cache / "archive-v0").mkdir()
    (cache / "archive-v0/dep").write_text("package")
    (cache / "wheels-v7/dep").symlink_to("../archive-v0/dep")
    return ["create", str(tmp_path / "kit"), "--cache", str(cache), "--extra", "cpu"]


def test_full_bundle(inputs, tmp_path, monkeypatch):
    calls = []

    def run(argv, **opts):
        calls.append(argv)
        if argv[:2] == ["podman", "save"]:
            Path(argv[3]).write_bytes(b"image")
        elif argv[:2] == ["uv", "sync"]:
            assert opts["env"]["UV_OFFLINE"] == "1"
            assert opts["env"]["UV_PYTHON_DOWNLOADS"] == "never"
            assert "--offline" in argv and "--frozen" in argv and argv[-2:] == ["--extra", "cpu"]
            cache = Path(argv[argv.index("--cache-dir") + 1])
            assert (cache / "wheels-v7/dep").read_text() == "package"
            (cache / "archive-v0/dep").write_text("mutated")

    monkeypatch.setattr(bundle.subprocess, "run", run)
    home = tmp_path / "home"
    monkeypatch.setenv("NANOPIPE_HOME", str(home))
    models = tmp_path / "models"
    models.mkdir()
    (models / "weights").write_bytes(b"model")
    teacher = tmp_path / "example.gguf"
    teacher.write_bytes(b"gguf")
    assert bundle.main(inputs + ["--models", str(models), "--teacher", str(teacher), "--image", "eval"]) == 0
    monkeypatch.setattr(source, "SOURCE", tmp_path / "target/nanochat")
    assert bundle.main(["install", inputs[1]]) == 0
    assert [call[:2] for call in calls] == [["podman", "save"], ["uv", "sync"], ["podman", "load"]]
    assert source._head(source.SOURCE) == source.PIN
    assert not (source.SOURCE / ".git/config").exists()
    assert (home / "models/weights").read_bytes() == b"model"
    assert (home / "teacher.gguf").read_bytes() == b"gguf"
    assert (home / "eval.tar").read_bytes() == b"image"
    assert bundle.main(["verify", inputs[1]]) == 0


@pytest.mark.parametrize("change", ["add", "remove", "edit", "escape"])
def test_tamper(inputs, tmp_path, change, monkeypatch):
    assert bundle.main(inputs + ["--tiny"]) == 0
    root = Path(inputs[1])
    dep = root / "cache/archive-v0/dep"
    if change == "edit":
        dep.write_text("changed")
    elif change == "remove":
        (root / "nanochat/nanochat/gpt.py").unlink()
    elif change == "add":
        (root / "extra").touch()
    else:
        dep.unlink()
        dep.symlink_to(tmp_path)
    monkeypatch.setattr(bundle.subprocess, "run", lambda *a, **kw: pytest.fail("unverified install"))
    assert bundle.main(["verify", inputs[1]]) == 2
    assert bundle.main(["install", inputs[1]]) == 2


def test_full_requires_all_resources(inputs):
    assert bundle.main(inputs) == 2
    assert not Path(inputs[1]).exists()
