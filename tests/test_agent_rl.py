"""Tiny-profile tests for stage 10 (agent-rl): sandbox runner, environment, tasks, training step, stage run."""
import json
import os
import subprocess
import time
from pathlib import Path

import pytest
import torch

from nanopipe.agent_rl.env import Environment, Limits, format_observation, parse_action
from nanopipe.agent_rl.policy import ScriptedPolicy, solution_script
from nanopipe.agent_rl.reward import group_normalize
from nanopipe.agent_rl.sandbox import LocalSandbox, OciSandbox, SandboxConfig, SandboxResult, open_sandbox
from nanopipe.agent_rl.tasks import STORE, available_tasks, curriculum_pool, load_tasks, unlocked_level
from nanopipe.agent_rl.train import TrainConfig, assign_group_rewards, make_optimizer, policy_gradient_update

ROOT = Path(__file__).resolve().parents[1]
LOCAL = SandboxConfig(backend="local", timeout_s=10)


def invoke(*args, home):
    return subprocess.run(args, cwd=ROOT, env={**os.environ, "NANOPIPE_HOME": str(home)}, text=True, capture_output=True)


@pytest.fixture(scope="module")
def fixture_home(tmp_path_factory):
    home = tmp_path_factory.mktemp("home")
    result = invoke("./nanopipe", "fixture", "--profile", "tiny", home=home)
    assert result.returncode == 0, result.stderr
    return home


@pytest.fixture(scope="module")
def tokenizer(fixture_home):
    os.environ["NANOPIPE_HOME"] = str(fixture_home)
    from nanopipe.core import load_checkpoint
    return load_checkpoint("rlvr", "tiny")[1]


# --- sandbox runner -------------------------------------------------------------------------

def test_local_sandbox_uses_throwaway_home_and_scrubbed_env(monkeypatch):
    monkeypatch.setenv("NANOPIPE_LEAK", "secret")
    with open_sandbox(LOCAL) as sandbox:
        assert isinstance(sandbox, LocalSandbox) and sandbox.unsafe
        result = sandbox.run('echo "$HOME|$PWD|${NANOPIPE_LEAK:-unset}"; touch made.txt')
        assert result.ok, result.stderr
        home, cwd, leak = result.stdout.strip().split("|")
        assert Path(home) == sandbox.home and Path(cwd).resolve() == sandbox.work.resolve() and leak == "unset"
        assert (sandbox.work / "made.txt").is_file()
        assert sandbox.run("exit 3").exit_code == 3
        root = sandbox.root
    assert not root.exists()


def test_local_sandbox_times_out_and_kills_the_process_group():
    with open_sandbox(SandboxConfig(backend="local", timeout_s=0.5)) as sandbox:
        started = time.time()
        result = sandbox.run("sleep 30 & sleep 30")
        assert result.timed_out and result.exit_code == 124 and not result.ok
        assert time.time() - started < 5
        assert sandbox.timeouts == 1


def test_oci_sandbox_has_no_network_and_mounts_only_its_own_directories():
    with OciSandbox(SandboxConfig(backend="oci", image="sandbox:test", shell="bashy")) as sandbox:
        argv = sandbox.argv("ls -la")
        assert not sandbox.unsafe and sandbox.network == "none"
        assert argv[:3] == ["bashy", "oci", "run"]
        flags = " ".join(argv)
        for flag in ("--network none", "--read-only", "--cap-drop ALL", "--security-opt no-new-privileges", "--pids-limit 256"):
            assert flag in flags
        mounts = [argv[i + 1] for i, a in enumerate(argv) if a == "-v"]
        assert mounts == [f"{sandbox.work}:/work", f"{sandbox.home}:/sandbox-home"]
        assert argv[-4:] == ["sandbox:test", "bashy", "-c", "ls -la"]
        assert "-e" in argv and "HOME=/sandbox-home" in argv
    with pytest.raises(ValueError):
        OciSandbox(SandboxConfig(backend="oci"))
    with pytest.raises(ValueError):
        open_sandbox(SandboxConfig(backend="cloud"))


def test_home_seed_is_mirrored_read_only(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / "seed" / "dir").mkdir(parents=True)
    (tmp_path / "seed" / "dir" / "f").write_text("x")
    with open_sandbox(SandboxConfig(backend="local", home_seed=("seed/dir",))) as sandbox:
        assert sandbox.run("cat $HOME/seed/dir/f").stdout == "x"
    with OciSandbox(SandboxConfig(backend="oci", image="i", home_seed=("seed/dir",))) as sandbox:
        assert f"{tmp_path}/seed/dir:/sandbox-home/seed/dir:ro" in sandbox.argv("true")
    with pytest.raises(FileNotFoundError):
        open_sandbox(SandboxConfig(backend="local", home_seed=("missing",)))


# --- protocol -------------------------------------------------------------------------------

def test_parse_action_and_observation():
    assert parse_action("I will list files.\n$ ls -la\n$ pwd") == ("command", "ls -la")
    assert parse_action("  DONE  ") == ("done", None)
    assert parse_action("$ touch a\nDONE") == ("command", "touch a")
    assert parse_action("just text") == ("invalid", None)
    assert parse_action("$") == ("invalid", None)
    result = SandboxResult(exit_code=1, stdout="a\n", stderr="bad\n", timed_out=False, wall_s=0.1)
    assert format_observation(result, 100) == "exit 1\na\nbad"
    assert format_observation(SandboxResult(0, "", "", False, 0.0), 100) == "exit 0"
    long = format_observation(SandboxResult(124, "x" * 50, "", True, 0.0), 10)
    assert long.startswith("exit 124 (timeout)\nxxxxxxxxxx\n...[truncated]")


# --- tasks and curriculum -------------------------------------------------------------------

def test_task_table_and_curriculum():
    tasks = load_tasks()
    assert len(tasks) >= 12 and {t.level for t in tasks} == {1, 2, 3}
    assert all(t.solution and t.check for t in tasks)
    assert all(STORE in t.requires for t in tasks if t.kind in ("todo", "sprint"))
    usable, unavailable = available_tasks(tasks, max_level=3, store_available=False)
    assert unavailable and all(STORE in t.requires for t in unavailable) and not any(STORE in t.requires for t in usable)
    usable2, unavailable2 = available_tasks(tasks, max_level=2, store_available=False)
    assert not unavailable2 and all(t.level <= 2 for t in usable2)
    assert [unlocked_level(s, 9, 3) for s in range(9)] == [1, 1, 1, 2, 2, 2, 3, 3, 3]
    assert unlocked_level(0, 2, 2) == 1 and unlocked_level(1, 2, 2) == 2 and unlocked_level(5, 0, 3) == 3
    assert all(t.level == 1 for t in curriculum_pool(tasks, 0, 9, 3))
    assert {t.level for t in curriculum_pool(tasks, 8, 9, 3)} == {1, 2, 3}


def test_every_shell_task_is_solved_by_its_reference_solution_and_not_by_noise(tokenizer):
    tasks = [t for t in load_tasks() if STORE not in t.requires]
    env = Environment(tokenizer, LOCAL, Limits(max_turns=6, max_new_tokens=256, max_episode_tokens=4096))
    for task in tasks:
        episode = env.run_episode(task, ScriptedPolicy(tokenizer, [solution_script(task)]))
        assert episode.outcome and episode.stop == "done", (task.id, episode.messages)
        assert episode.commands == len(task.solution) and episode.turns == len(task.solution) + 1
        assert len(episode.ids) == len(episode.mask) and sum(episode.mask) == episode.generated_tokens > 0
        assert episode.messages[0]["role"] == "user" and episode.messages[-1]["content"] == "DONE"
    noisy = env.run_episode(tasks[0], ScriptedPolicy(tokenizer, [["no command here", "$ ls"]]))
    assert not noisy.outcome and noisy.stop == "done" and noisy.turns == 3 and noisy.commands == 1
    assert noisy.messages[2]["content"].startswith("error: reply with")
    assert noisy.messages[4]["content"].startswith("exit 0")


def test_episode_budgets(tokenizer):
    task = [t for t in load_tasks() if t.id == "touch-report"][0]
    env = Environment(tokenizer, LOCAL, Limits(max_turns=1, max_new_tokens=64, max_episode_tokens=4096))
    episode = env.run_episode(task, ScriptedPolicy(tokenizer, [solution_script(task)]))
    assert episode.outcome and episode.stop == "turns" and episode.turns == 1 and episode.messages[-1]["role"] == "assistant"
    prompt_len = len(tokenizer.render_conversation({"messages": [{"role": "user", "content": env.first_message(task)}]})[0])
    env = Environment(tokenizer, LOCAL, Limits(max_turns=4, max_new_tokens=64, max_episode_tokens=prompt_len + 12))
    episode = env.run_episode(task, ScriptedPolicy(tokenizer, [["$ touch report.txt", "$ ls", "DONE"]]))
    assert episode.stop == "tokens" and episode.turns <= 2 and len(episode.ids) <= prompt_len + 12 + 1


@pytest.mark.skipif(os.environ.get("NANOPIPE_AGENT_RL_STORE") != "1",
                    reason="bashy todo/sprint in a fresh HOME fetch bashy's source and Go (dogfood issue 47152899); set NANOPIPE_AGENT_RL_STORE=1 to run")
def test_store_tasks_are_solved_by_their_reference_solutions(tokenizer):
    tasks = [t for t in load_tasks() if STORE in t.requires]
    env = Environment(tokenizer, SandboxConfig(backend="local", timeout_s=120), Limits(max_turns=6, max_new_tokens=256, max_episode_tokens=4096))
    for task in tasks:
        episode = env.run_episode(task, ScriptedPolicy(tokenizer, [solution_script(task)]))
        assert episode.outcome, (task.id, episode.messages)


# --- rewards and training -------------------------------------------------------------------

def test_group_rewards_and_policy_gradient_update(fixture_home, tokenizer):
    from nanopipe.core import load_checkpoint
    model, _, _ = load_checkpoint("rlvr", "tiny")
    tasks = {t.id: t for t in load_tasks()}
    env = Environment(tokenizer, LOCAL, Limits(max_turns=4, max_new_tokens=128, max_episode_tokens=2048))
    task = tasks["write-greeting"]
    good = env.run_episode(task, ScriptedPolicy(tokenizer, [solution_script(task)]))
    bad = env.run_episode(task, ScriptedPolicy(tokenizer, [["$ echo hi > other.txt", "DONE"]]))
    assign_group_rewards(task, [good, bad], None)
    assert (good.reward, bad.reward) == (1.0, 0.0)

    class FakeRM:
        name = "fake"

        def score(self, messages):
            return float(sum(len(m["content"]) for m in messages if m["role"] == "assistant"))

    readme = tasks["readme-open-ended"]
    short = env.run_episode(readme, ScriptedPolicy(tokenizer, [["$ printf 'main.sh util.sh\\n' > README.md", "DONE"]]))
    longer = env.run_episode(readme, ScriptedPolicy(tokenizer, [solution_script(readme)]))
    missing = env.run_episode(readme, ScriptedPolicy(tokenizer, [["DONE"]]))
    assign_group_rewards(readme, [short, longer, missing], FakeRM())
    assert short.outcome and longer.outcome and not missing.outcome
    assert missing.reward == 0.0 and 0.5 <= short.reward < longer.reward == 1.0
    assert group_normalize([1.0, 1.0]) == [1.0, 1.0] and group_normalize([float("-inf"), 2.0]) == [0.0, 1.0]

    optimizer = make_optimizer(model, TrainConfig())
    before = {k: v.clone() for k, v in model.state_dict().items()}
    pad = tokenizer.encode_special("<|assistant_end|>")
    skipped = policy_gradient_update(model, optimizer, [[good, good]], 1.0, pad)
    assert not skipped["updated"] and skipped["groups_skipped"] == 1
    assert all(torch.equal(before[k], v) for k, v in model.state_dict().items())
    update = policy_gradient_update(model, optimizer, [[good, bad], [short, longer, missing]], 1.0, pad)
    assert update["updated"] and update["groups_used"] == 2 and update["tokens"] > 0
    assert not torch.equal(before["lm_head.weight"], model.state_dict()["lm_head.weight"])
    assert all(torch.isfinite(v).all() for v in model.state_dict().values())


# --- the stage ------------------------------------------------------------------------------

def test_stage_runs_on_the_tiny_fixture_and_records_a_pass_rate_delta(fixture_home):
    result = invoke("bashy", "--bashsharp", "stages/10-agent-rl.bsh", "--profile", "tiny", home=fixture_home)
    assert result.returncode == 0, (result.stdout, result.stderr)
    run_dir = fixture_home / "runs/tiny/10-agent-rl"
    assert (run_dir / "DONE").is_file() and (run_dir / "episodes.jsonl").is_file() and (run_dir / "agent_rl.log").is_file()
    record = json.loads((run_dir / "metrics.json").read_text())
    assert record["stage"] == "agent-rl" and record["input"].endswith("09-rlvr")
    metrics = record["metrics"]
    for key in ("pass_rate_before", "pass_rate_after", "pass_rate_delta", "tasks_used", "tasks_unavailable", "train", "sandbox"):
        assert key in metrics
    assert metrics["pass_rate_delta"] == pytest.approx(metrics["pass_rate_after"] - metrics["pass_rate_before"])
    assert metrics["sandbox"]["backend"] == "local" and metrics["sandbox"]["unsafe"] is True
    assert metrics["train"]["steps"] == 2 and len(metrics["train"]["reward_curve"]) == 2
    assert metrics["train"]["curriculum_levels"] == [1, 2]
    assert metrics["train"]["episodes"] == 2 * 2 * 2 and metrics["train"]["mean_turns"] > 0
    assert metrics["train"]["stops"]["tokens"] == 0, "the tiny token budget must leave room for at least one turn"
    assert all(t.startswith(("todo", "sprint")) is False for t in metrics["tasks_used"])
    episodes = [json.loads(line) for line in (run_dir / "episodes.jsonl").read_text().splitlines()]
    assert {e["phase"] for e in episodes} == {"before", "train", "after"}
    assert (run_dir / "ckpt" / "model_000000.pt").is_file()
    os.environ["NANOPIPE_HOME"] = str(fixture_home)
    from nanopipe.core import load_checkpoint
    model, _, meta = load_checkpoint("agent-rl", "tiny")
    assert meta["model_config"]["n_layer"] == 2


def test_stage_refuses_without_the_stage_09_input(tmp_path):
    result = invoke("bashy", "--bashsharp", "stages/10-agent-rl.bsh", "--profile", "tiny", home=tmp_path)
    assert result.returncode == 2 and "missing input" in result.stderr and not result.stdout
    assert not (tmp_path / "runs/tiny/10-agent-rl/DONE").exists()
