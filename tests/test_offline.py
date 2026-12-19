"""Isolated refusal checks. No model, registry or cloud connections are made."""
import os
import re
import subprocess
import sys

import pytest

from nanopipe import adapters, hf, source
from nanopipe.data import sources
from nanopipe.eval import general
from nanopipe.offline import OfflineError, check_adapter


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    monkeypatch.setenv("NANOPIPE_OFFLINE", "1")
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    monkeypatch.setattr(source, "SOURCE", tmp_path / "nanochat")


def test_sources_and_model(tmp_path, monkeypatch):
    monkeypatch.setattr(source, "_git", lambda *a, **kw: pytest.fail("git called"))
    with pytest.raises(OfflineError, match="nanochat"):
        source.ensure_source(fetch=True)
    with pytest.raises(OfflineError, match="nanoGPT"):
        source.code_repo("nanoGPT", fetch=True)
    with pytest.raises(OfflineError, match="Qwen"):
        hf.fetch("hf:Qwen/Qwen3-0.6B@" + "a"*40, tmp_path, api=object(), download=pytest.fail)
    (source.SOURCE / ".git").mkdir(parents=True)
    head = source.SOURCE / ".git/HEAD"
    head.write_text("0"*40)
    with pytest.raises(OfflineError, match="nanochat"):
        source.ensure_source(fetch=True)
    head.write_text(source.PIN)
    monkeypatch.setattr(sys, "path", sys.path[:])
    assert source.ensure_source(fetch=True) == source.SOURCE


def test_data_and_eval(monkeypatch):
    import huggingface_hub
    def cache_only(**kwargs):
        assert kwargs.get("local_files_only")
        raise FileNotFoundError
    monkeypatch.setattr(huggingface_hub, "snapshot_download", cache_only)
    monkeypatch.setattr(huggingface_hub, "HfApi", pytest.fail)
    monkeypatch.setattr(subprocess, "run", pytest.fail)
    with pytest.raises(OfflineError, match="gsm8k"):
        next(sources.hub_rows(sources.MATH, "train", [], "mit"))
    with pytest.raises(OfflineError, match="S3"):
        sources.code_content({"blob_id": "a"*40})
    assert sources.code_content({"content": "local"}) == "local"
    with pytest.raises(OfflineError, match="gsm8k"):
        next(general._hub_rows("gsm8k"))


@pytest.mark.parametrize("name", ["teacher", "judge"])
def test_remote_endpoints(name):
    with pytest.raises(OfflineError, match=name):
        adapters.call(name, url="https://127.0.0.1@remote.invalid/")
    check_adapter(name, {"url": "http://127.0.0.1:8080"})


@pytest.mark.parametrize("request_args", [
    dict(operation="agent_argv", config={"image": "missing"}),
    dict(operation="reward", tiny=False, image="missing"),
    dict(operation="trajectory_argv", engine=["bashy", "oci"], image="missing"),
])
def test_missing_image(monkeypatch, request_args):
    def inspect(argv, **kwargs):
        assert argv[-3:] == ["image", "inspect", "missing"]
        raise subprocess.CalledProcessError(1, argv)
    monkeypatch.setattr(subprocess, "run", inspect)
    with pytest.raises(OfflineError, match="missing"):
        if request_args["operation"] == "agent_argv":
            from nanopipe.agent_rl.sandbox import OciSandbox, SandboxConfig
            with OciSandbox(SandboxConfig(backend="oci", image="missing")) as sandbox:
                sandbox.run("true")
        elif request_args["operation"] == "trajectory_argv":
            from nanopipe.trajectories.sandbox import OciSandbox
            with OciSandbox("missing").session() as session:
                session.run("true", 5)
        else:
            adapters.call("sandbox", **request_args)


def test_no_implicit_pull(tmp_path, monkeypatch):
    if os.name == "nt":
        pytest.skip("POSIX fake executable")
    runtime = tmp_path / "podman"
    runtime.write_text('#!/bin/sh\necho "$@"\n')
    runtime.chmod(0o755)
    result = adapters.run([runtime, "run", "local", "true"], timeout=5)
    assert "--pull=never" in result["stdout"].split()


@pytest.mark.parametrize(("script", "resources"), [
    ("cloud/pass1", ["AWS", "uv sync", "teacher GGUF", "sandbox image"]),
    ("gpu-host/smoke-setup", ["ROCm", "teacher GGUF", "Git"]),
    ("gpu-host/smoke-run", ["sandbox image"]),
])
def test_bootstrap(script, resources):
    result = subprocess.run(["bashy", "--bashsharp", str(source.ROOT / f"tools/{script}.bsh")],
                            capture_output=True, text=True)
    assert result.returncode == 2
    for resource in resources:
        assert resource in result.stderr


def test_offline_library_defaults():
    subprocess.run([sys.executable, "-c",
                    "import nanopipe,os; assert os.environ['HF_HUB_OFFLINE']==os.environ['UV_OFFLINE']=='1'"],
                   check=True)


def test_standalone_dag_guards():
    for dag in (source.ROOT / "shapeware").glob("*/dag.md"):
        for code in re.findall(r"```bash\n(.*?)```", dag.read_text(), re.S):
            for line in code.splitlines():
                if "git clone" in line:
                    assert "NANOPIPE_OFFLINE" in line and "exit 2" in line, dag
                if "uv sync --extra" in line or "uv run --no-sync" in line:
                    assert "UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never" in code, dag
