"""End-to-end chain: every stage runs on the previous stage's real output (no fixture checkpoints).

Regression guard for the S13 integration finding: the CLI/dag path once fell back to a passthrough
stub for stages whose module had no `run_stage` handler, so the chain "passed" without training.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHAIN = ["data", "tokenizer", "pretrain", "midtrain", "longctx", "trajectories", "sft", "rm",
         "dpo", "rlvr", "agent-rl", "distill", "release"]
REGISTRY = json.loads((ROOT / "stages/stages.yaml").read_text())["stages"]
RUNGS = json.loads((ROOT / "stages/pipelines.yaml").read_text())["pipelines"]


def cli(tmp_path, *args, **overrides):
    env = dict(os.environ, NANOPIPE_HOME=str(tmp_path), BASHY_HINTS="off", **overrides)
    return subprocess.run([str(ROOT / "nanopipe"), *args], cwd=ROOT, env=env,
                          capture_output=True, text=True)


@pytest.mark.parametrize("rung", list(RUNGS))
def test_every_rung_from_empty_home(tmp_path, rung):
    result = cli(tmp_path, "chain", "--profile", "tiny", PIPELINE=rung)
    assert result.returncode == 0, result.stderr[-2000:]
    selected = RUNGS[rung]
    assert {p.name.split("-", 1)[1] for p in (tmp_path / "runs/tiny").iterdir()} == set(selected)
    for stage in selected:
        item = next(s for s in REGISTRY if s["name"] == stage)
        directory = tmp_path / "runs/tiny" / f'{item["number"]}-{stage}'
        assert (directory / "DONE").is_file(), stage
    if rung == "chat":
        metrics = json.loads((tmp_path / "runs/tiny/06-sft/metrics.json").read_text())
        assert metrics["metrics"]["examples_trajectories"] == 0
        assert "trajectories: trajectories stage not selected" in (tmp_path / "runs/tiny/06-sft/log.txt").read_text()


def test_selection_and_refusals(tmp_path):
    chain = cli(tmp_path, "stages", "--json", PIPELINE="chat")
    assert chain.returncode == 0, chain.stderr
    rows = json.loads(chain.stdout)["stages"]
    assert [row["name"] for row in rows] == RUNGS["chat"]
    assert rows[-1]["input"] == "pretrain"
    with_eval = cli(tmp_path, "stages", "--json", STAGES="data,tokenizer,pretrain,sft,eval")
    assert with_eval.returncode == 0
    assert json.loads(with_eval.stdout)["stages"][-1]["input"] == "sft"
    cases = [
        ({"STAGES": "data,nope"}, "unknown stage"),
        ({"STAGES": "tokenizer,data"}, "out of pipeline order"),
        ({"STAGES": "sft"}, "no earlier checkpoint"),
        ({"STAGES": "tokenizer"}, "missing data input"),
        ({"PIPELINE": "nope"}, "unknown pipeline"),
        ({"PIPELINE": "minimal", "PRETRAIN_IMPL": "missing"}, "unknown implementation"),
    ]
    for env, reason in cases:
        result = cli(tmp_path, "stages", **env)
        assert result.returncode == 2 and reason in result.stderr and not result.stdout


def test_every_registered_stage_can_run_alone(tmp_path):
    home = tmp_path / "home"
    manifest = home / "data/tiny/manifest.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text("{}")
    tokenizer = home / "tokenizer/tiny/tokenizer.pkl"
    tokenizer.parent.mkdir(parents=True)
    tokenizer.write_bytes(b"fixture")
    stub = tmp_path / "stage.bsh"
    stub.write_text('#!/usr/bin/env -S bashy --bashsharp\nprintf "%s\\n" "$NANOPIPE_CURRENT_STAGE"\n')
    registry = json.loads((ROOT / "stages/stages.yaml").read_text())
    for stage in registry["stages"]:
        stage["implementations"]["default"] = str(stub)
        if stage["kind"] == "checkpoint":
            marker = home / "runs/tiny" / f'{stage["number"]}-{stage["name"]}' / "DONE"
            marker.parent.mkdir(parents=True)
            marker.write_text("ok\n")
    registry_path = tmp_path / "registry.yaml"
    registry_path.write_text(json.dumps(registry))
    for stage in registry["stages"]:
        name = stage["name"]
        result = cli(home, "run", name, "--profile", "tiny", NANOPIPE_STAGE_REGISTRY=str(registry_path))
        assert result.returncode == 0, (name, result.stderr)
        assert result.stdout.strip() == name
    result = cli(home, "run", "eval", "--profile", "tiny", STAGES="eval",
                 NANOPIPE_STAGE_REGISTRY=str(registry_path))
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "eval"
    for rung in RUNGS.values():
        stages = ",".join([*rung, "eval"])
        result = cli(home, "stages", "--json", STAGES=stages,
                     NANOPIPE_STAGE_REGISTRY=str(registry_path))
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)["stages"][-1]["name"] == "eval"
        result = cli(home, "run", "eval", "--profile", "tiny", STAGES=stages,
                     NANOPIPE_STAGE_REGISTRY=str(registry_path))
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == "eval"


def test_init_rejects_tokenizer_and_model_mismatch(tmp_path):
    source_home = tmp_path / "source"
    assert cli(source_home, "fixture", "--profile", "tiny").returncode == 0
    current_home = tmp_path / "current"
    shutil.copytree(source_home, current_home)
    source = source_home / "runs/tiny/03-pretrain"
    token = current_home / "tokenizer/tiny/tokenizer.pkl"
    token.write_bytes(token.read_bytes() + b"mismatch")
    result = cli(current_home, "run", "sft", "--profile", "tiny", STAGES="sft", INIT_FROM=str(source))
    assert result.returncode == 2 and "tokenizer does not match" in result.stderr
    shutil.copy2(source_home / "tokenizer/tiny/tokenizer.pkl", token)
    metadata = source / "ckpt/meta_000000.json"
    body = json.loads(metadata.read_text())
    body["model_config"]["n_layer"] += 1
    metadata.write_text(json.dumps(body))
    result = cli(current_home, "run", "sft", "--profile", "tiny", STAGES="sft", INIT_FROM=str(source))
    assert result.returncode == 2 and "model config does not match" in result.stderr


@pytest.mark.parametrize("home_value", [None, "relative-home"])
def test_home_is_resolved_from_callers_directory(tmp_path, home_value):
    env = dict(os.environ, PIPELINE="minimal", BASHY_HINTS="off")
    env.pop("NANOPIPE_HOME", None)
    if home_value:
        env["NANOPIPE_HOME"] = home_value
    launcher = str(ROOT / "nanopipe")
    result = subprocess.run([launcher, "run", "data", "--profile", "tiny"], cwd=tmp_path,
                            env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    result = subprocess.run([launcher, "status", "--profile", "tiny"], cwd=tmp_path,
                            env=env, capture_output=True, text=True)
    assert result.returncode == 0 and result.stdout.splitlines()[0] == "01 data: DONE"
    expected = tmp_path / (home_value or ".nanopipe") / "runs/tiny/01-data/DONE"
    assert expected.is_file()


@pytest.mark.parametrize("stage", [s["name"] for s in REGISTRY if s["kind"] == "checkpoint" and "checkpoint" in s["consumes"]])
def test_each_checkpoint_stage_from_init(tmp_path, stage):
    home = tmp_path / "home"
    assert cli(home, "fixture", "--profile", "tiny").returncode == 0
    source = home / "runs/tiny/03-pretrain"
    result = cli(home, "run", stage, "--profile", "tiny", STAGES=stage, INIT_FROM=str(source))
    assert result.returncode == 0, result.stderr[-2000:]
    item = next(s for s in REGISTRY if s["name"] == stage)
    directory = home / "runs/tiny" / f'{item["number"]}-{stage}'
    assert (directory / "DONE").is_file()
    assert json.loads((directory / "metrics.json").read_text())["input"] == str(source)


def test_registry_add_and_skip_dummy_stage(tmp_path):
    registry = json.loads((ROOT / "stages/stages.yaml").read_text())
    dummy = tmp_path / "dummy.bsh"
    dummy.write_text("""#!/usr/bin/env -S bashy --bashsharp
target="$NANOPIPE_HOME/runs/tiny/03a-dummy"
mkdir -p "$target"
cp -R "$NANOPIPE_RESOLVED_INPUT/ckpt" "$target/ckpt"
printf '{"stage":"dummy","metrics":{"impl":"default"}}\\n' > "$target/metrics.json"
printf 'dummy\\n' > "$target/log.txt"
printf 'ok\\n' > "$target/DONE"
""")
    registry["stages"].append(dict(name="dummy", order=4, number="03a", kind="checkpoint",
                                   consumes=["checkpoint"], produces=["checkpoint"], file=str(dummy),
                                   implementations={"default": str(dummy)}))
    path = tmp_path / "registry.yaml"
    path.write_text(json.dumps(registry))
    home = tmp_path / "home"
    stages = "data,tokenizer,pretrain,dummy,sft"
    result = cli(home, "chain", STAGES=stages, NANOPIPE_STAGE_REGISTRY=str(path))
    assert result.returncode == 0, result.stderr[-2000:]
    assert (home / "runs/tiny/03a-dummy/DONE").is_file()
    assert json.loads((home / "runs/tiny/06-sft/metrics.json").read_text())["input"] == str(home / "runs/tiny/03a-dummy")
    result = cli(home, "chain", STAGES="data,tokenizer,pretrain,sft", NANOPIPE_STAGE_REGISTRY=str(path))
    assert result.returncode == 0, result.stderr[-2000:]
    assert json.loads((home / "runs/tiny/06-sft/metrics.json").read_text())["input"] == str(home / "runs/tiny/03-pretrain")


@pytest.mark.skipif(shutil.which("bashy") is None, reason="bashy is required to run stage files")
def test_tiny_chain_runs_every_stage_for_real(tmp_path):
    env = dict(os.environ, NANOPIPE_HOME=str(tmp_path), PROFILE="tiny")
    nanopipe = [str(ROOT / "nanopipe")]  # the repo launcher (a shell script)
    subprocess.run(nanopipe + ["fixture", "--profile", "tiny"], cwd=ROOT, env=env, check=True,
                   capture_output=True)
    shutil.rmtree(tmp_path / "runs")  # keep only the fixture's seed data; stages must make the rest
    for stage in CHAIN:
        result = subprocess.run(nanopipe + ["run", stage, "--profile", "tiny"], cwd=ROOT, env=env,
                                capture_output=True, text=True)
        assert result.returncode == 0, (stage, result.stderr[-2000:])
    for directory in sorted((tmp_path / "runs" / "tiny").iterdir()):
        metrics = json.loads((directory / "metrics.json").read_text())
        assert (directory / "DONE").is_file(), directory.name
        assert not metrics["metrics"].get("stub"), f"{directory.name} ran as a passthrough stub"
