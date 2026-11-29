"""Tiny-profile checks for stage 05a-trajectories: fake teacher, local runner, CPU, seconds."""
import json
import os
import shutil
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from nanopipe.trajectories.generate import (extract_command, is_done, preference_pairs, run_episode,
                                            sft_examples)
from nanopipe.trajectories.sandbox import LocalSandbox, OciSandbox, SandboxError, make_sandbox
from nanopipe.trajectories.tasks import TaskError, load_tasks, prompt_hash
from nanopipe.trajectories.teacher import CLEARED_TEACHERS, FakeTeacher, OpenAITeacher, TeacherError

ROOT = Path(__file__).resolve().parents[1]
STAGE = "stages/05a-trajectories.bsh"
TASKS = ROOT / "data/trajectories/tasks.jsonl"
METRIC_KEYS = {"stage", "profile", "seed", "input", "started", "finished", "wall_s", "device", "torch", "peak_mem_bytes", "metrics"}


def invoke(*args, home, **env):
    clean = {k: v for k, v in os.environ.items() if not k.startswith("TRAJ_")}
    return subprocess.run(args, cwd=ROOT, env={**clean, "NANOPIPE_HOME": str(home), **env}, text=True, capture_output=True)


def stage(home, **env):
    return invoke("bashy", "--bashsharp", STAGE, "--profile", "tiny", home=home, **env)


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


@pytest.fixture(scope="module")
def fixture_home(tmp_path_factory):
    home = tmp_path_factory.mktemp("home")
    result = invoke("./nanopipe", "fixture", "--profile", "tiny", home=home)
    assert result.returncode == 0, result.stderr
    return home


def test_stage_writes_labelled_set_pairs_and_card(fixture_home):
    result = stage(fixture_home)
    assert result.returncode == 0, (result.stdout, result.stderr)
    directory = fixture_home / "runs/tiny/05a-trajectories"
    assert (directory / "DONE").is_file()
    record = json.loads((directory / "metrics.json").read_text())
    assert set(record) == METRIC_KEYS
    assert record["stage"] == "trajectories" and record["device"] == "cpu"
    metrics = record["metrics"]
    assert all(isinstance(value, (int, float)) for value in metrics.values())
    trajectories = rows(directory / "trajectories.jsonl")
    assert len(trajectories) == metrics["episodes"] > 0
    assert metrics["passed"] > 0 and metrics["failed"] > 0
    assert metrics["passed"] == sum(t["passed"] for t in trajectories)
    assert {t["domain"] for t in trajectories} == {"bash", "bashsharp"}
    for t in trajectories:
        assert isinstance(t["passed"], bool) and t["split"] == "train" and t["n_tokens"] > 0
        assert t["steps"] and all("exit_code" in step for step in t["steps"])
        assert [m["role"] for m in t["messages"]] == ["user", "assistant"] * (len(t["messages"]) // 2)
    sft = rows(directory / "sft.jsonl")
    assert len(sft) == metrics["sft_examples"] == metrics["passed"]
    assert all(example["messages"][-1] == {"role": "assistant", "content": "DONE"} for example in sft)
    by_id = {t["id"]: t for t in trajectories}
    pairs = rows(directory / "pairs.jsonl")
    assert len(pairs) == metrics["pairs"] > 0
    for pair in pairs:
        chosen, rejected = by_id[pair["chosen"]["trajectory_id"]], by_id[pair["rejected"]["trajectory_id"]]
        assert chosen["passed"] and not rejected["passed"] and chosen["task_id"] == rejected["task_id"]
        assert pair["kind"] == "pass_vs_fail" and pair["label_source"] == "verifier"
    card = (directory / "dataset_card.md").read_text()
    info = json.loads((directory / "card.json").read_text())
    assert info["teacher"]["model"] in card and "Licence" in card and "Version (revision)" in card
    assert "Test artefact" in card and "UNSAFE" in card and "train only" in card
    assert metrics["sandbox_unsafe"] == 1 and metrics["teacher_fake"] == 1 and metrics["heldout_leaks"] == 0
    # The same seed gives the same episodes.
    assert stage(fixture_home).returncode == 0
    assert [(t["id"], t["passed"], t["messages"]) for t in rows(directory / "trajectories.jsonl")] == [(t["id"], t["passed"], t["messages"]) for t in trajectories]


def test_stage_refuses_missing_inputs_and_unsafe_combinations(fixture_home, tmp_path):
    cases = [
        (tmp_path, {}),                                                       # no tokenizer: fixture not built
        (fixture_home, {"TRAJ_TASKS": str(tmp_path / "absent.jsonl")}),       # no task manifest
        (fixture_home, {"TRAJ_TEACHER": "qwen3-coder-30b-a3b-instruct"}),     # real model on the local runner
        (fixture_home, {"TRAJ_TEACHER": "some-uncleared-model", "TRAJ_SANDBOX": "oci", "TRAJ_OCI_IMAGE": "x"}),
        (fixture_home, {"TRAJ_SANDBOX": "oci", "TRAJ_OCI_IMAGE": ""}),        # oci without an image
        (fixture_home, {"TRAJ_DOMAINS": "no-such-domain"}),                   # nothing to do
    ]
    for home, env in cases:
        (fixture_home / "runs/tiny/05a-trajectories/DONE").unlink(missing_ok=True)
        result = stage(home, **env)
        assert result.returncode == 2, (env, result.stdout, result.stderr)
        assert result.stderr and not result.stdout
        assert not (home / "runs/tiny/05a-trajectories/DONE").exists()


def test_heldout_tasks_never_reach_the_output(fixture_home, tmp_path):
    seed_tasks = rows(TASKS)[:3]
    held = dict(seed_tasks[1], id="bash-heldout-1", split="heldout", prompt="A held-out prompt.")
    same_prompt = dict(seed_tasks[2], id="bash-train-copy-of-heldout", prompt="Listed  in the HELD-OUT manifest.")
    manifest = tmp_path / "tasks.jsonl"
    manifest.write_text("".join(json.dumps(t) + "\n" for t in [seed_tasks[0], held, seed_tasks[1], same_prompt]))
    heldout = tmp_path / "heldout.json"
    heldout.write_text(json.dumps({"tasks": [{"id": seed_tasks[1]["id"], "split": "heldout"},
                                             {"sha256": prompt_hash("listed in the held-out manifest.")}]}))
    tasks, counts = load_tasks(manifest, heldout)
    assert [t["id"] for t in tasks] == [seed_tasks[0]["id"]] and counts["tasks_heldout_excluded"] == 3
    result = stage(fixture_home, TRAJ_TASKS=str(manifest), TRAJ_HELDOUT=str(heldout))
    assert result.returncode == 0, result.stderr
    directory = fixture_home / "runs/tiny/05a-trajectories"
    assert {t["task_id"] for t in rows(directory / "trajectories.jsonl")} == {seed_tasks[0]["id"]}
    assert json.loads((directory / "metrics.json").read_text())["metrics"]["tasks_heldout_excluded"] == 3
    with pytest.raises(TaskError):
        load_tasks(manifest, tmp_path / "absent.json")


def test_shipped_tasks_are_train_only_and_verifiers_discriminate():
    tasks, counts = load_tasks(TASKS)
    assert counts["tasks_heldout_excluded"] == 0 and {t["domain"] for t in tasks} == {"bash", "bashsharp", "todo"}
    assert all(t["split"] == "train" and t["reference"] for t in tasks)
    sandbox = LocalSandbox()
    for task in (t for t in tasks if t["domain"] != "todo"):
        teacher = FakeTeacher(tasks)
        assert run_episode(task, teacher, sandbox, seed=0)["passed"], task["id"]
        assert not run_episode(task, teacher, sandbox, seed=1)["passed"], task["id"]


def test_missing_tool_skips_task(fixture_home, tmp_path):
    seed_tasks = rows(TASKS)[:2]
    seed_tasks[1]["needs"] = ["nanopipe-no-such-tool"]
    manifest = tmp_path / "tasks.jsonl"
    manifest.write_text("".join(json.dumps(t) + "\n" for t in seed_tasks))
    assert stage(fixture_home, TRAJ_TASKS=str(manifest)).returncode == 0
    metrics = json.loads((fixture_home / "runs/tiny/05a-trajectories/metrics.json").read_text())["metrics"]
    assert metrics["tasks_skipped_missing_tool"] == 1 and metrics["episodes"] == 2


def test_local_runner_uses_throwaway_home_and_times_out():
    sandbox = LocalSandbox()
    assert sandbox.unsafe and sandbox.describe()["network_isolated"] is False
    with sandbox.session() as session:
        root = session.root
        result = session.run('echo "$HOME"; pwd; echo data > kept.txt; env | grep -c "^TRAJ_\\|^NANOPIPE_" || true', 10)
        home_line, cwd_line, leaked = result.stdout.split()
        assert Path(home_line) == root / "home" and Path(cwd_line) == root / "work" and leaked == "0"
        assert session.run("cat kept.txt", 10).stdout == "data\n"      # state persists across commands
        slow = session.run("sleep 30", 0.5)
        assert slow.timed_out and slow.exit_code == 124
    assert not root.exists()


def test_oci_runner_command_has_no_network(tmp_path):
    sandbox = make_sandbox("oci", "example/image:1")
    argv = sandbox.argv(tmp_path, "echo hi", 30)
    assert argv[:3] == ["bashy", "oci", "run"] and "--network=none" in argv and "--rm" in argv
    assert "HOME=/sandbox/home" in argv and f"{tmp_path}:/sandbox" in argv and argv[-4:] == ["example/image:1", "bash", "-c", "echo hi"]
    assert sandbox.describe()["network_isolated"] is False      # not proven until check() has run
    with pytest.raises(SandboxError):
        OciSandbox("")
    with pytest.raises(SandboxError):
        make_sandbox("docker")
    # check() refuses a sandbox that reports any interface besides loopback.
    fake_engine = tmp_path / "engine"
    fake_engine.write_text("#!/bin/sh\necho lo; echo eth0\n")
    fake_engine.chmod(0o755)
    with pytest.raises(SandboxError, match="eth0"):
        OciSandbox("example/image:1", engine=(str(fake_engine),)).check()
    fake_engine.write_text("#!/bin/sh\necho lo\n")
    isolated = OciSandbox("example/image:1", engine=(str(fake_engine),))
    isolated.check()
    assert isolated.describe()["network_isolated"] is True


@pytest.mark.slow
def test_oci_runner_real_container_has_no_network():
    image = os.environ.get("TRAJ_OCI_IMAGE")
    if not image or shutil.which("bashy") is None:
        pytest.skip("set TRAJ_OCI_IMAGE to an image present on this host")
    sandbox = OciSandbox(image)
    sandbox.check()
    with sandbox.session() as session:
        assert session.run("echo ok > f && cat f", 60).stdout == "ok\n"
        assert session.run("cat f", 60).stdout == "ok\n"


def test_parsing_and_pairs():
    assert extract_command("Sure.\n```bash\nls -l\n```\nDONE") == "ls -l"
    assert extract_command("```\ncat <<'EOF' > f\nx\nEOF\n```") == "cat <<'EOF' > f\nx\nEOF"
    assert extract_command("I think we are finished") is None and extract_command("```bash\n\n```") is None
    assert is_done(" done.\n") and not is_done("not done")
    def traj(task, policy, sample, passed, command):
        return {"id": f"{task}#{policy}#{sample}", "task_id": task, "domain": "bash", "policy": policy, "model": policy,
                "system": "s", "passed": passed, "finished": True, "error": None, "invalid_turns": 0, "n_tokens": 1,
                "messages": [{"role": "user", "content": "p"}, {"role": "assistant", "content": command}]}
    mixed = [traj("a", "teacher", 0, True, "good"), traj("a", "student", 0, False, "bad"), traj("a", "teacher", 1, False, "worse"),
             traj("b", "teacher", 0, False, "x"), traj("c", "teacher", 0, True, "same"), traj("c", "teacher", 1, False, "same")]
    pairs = preference_pairs(mixed)
    assert [(p["task_id"], p["kind"]) for p in pairs] == [("a", "teacher_vs_student"), ("a", "pass_vs_fail")]
    assert len(sft_examples(mixed)) == 2


def test_invalid_replies_and_turn_limit():
    class Chatty:
        name = "chatty"
        def complete(self, messages, seed):
            return "Let me think about it."
    task = load_tasks(TASKS)[0][0]
    t = run_episode(task, Chatty(), LocalSandbox(), max_turns=3)
    assert not t["passed"] and not t["finished"] and t["invalid_turns"] == 3 and not t["steps"]
    assert not sft_examples([dict(t, passed=True, n_tokens=1)])
    broken = dict(task, setup="exit 7")
    assert run_episode(broken, Chatty(), LocalSandbox())["error"] == "setup failed (exit 7)"


def test_openai_teacher_against_local_endpoint():
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, payload):
            body = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._send({"data": [{"id": "served-name"}]})

        def do_POST(self):
            seen.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            self._send({"choices": [{"message": {"role": "assistant", "content": "```bash\necho hi\n```"}}]})

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_port}/v1"
        teacher = OpenAITeacher("gpt-oss-20b", url, "served-name", temperature=0.5, max_new_tokens=32)
        teacher.check()
        assert teacher.identity["licence"] == "Apache-2.0" and teacher.identity["revision"] == CLEARED_TEACHERS["gpt-oss-20b"]["revision"]
        assert teacher.identity["server_models"] == ["served-name"]
        assert extract_command(teacher.complete([{"role": "user", "content": "hi"}], seed=7)) == "echo hi"
        path, body = seen[0]
        assert path == "/v1/chat/completions" and body["model"] == "served-name" and body["seed"] == 7 and body["max_tokens"] == 32
    finally:
        server.shutdown()
    with pytest.raises(TeacherError, match="not licence-cleared"):
        OpenAITeacher("gpt-4", url, "x")
    with pytest.raises(TeacherError, match="locally"):
        OpenAITeacher("gpt-oss-20b", "https://api.example.com/v1", "x")
    with pytest.raises(TeacherError, match="not reachable"):
        OpenAITeacher("gpt-oss-20b", "http://127.0.0.1:9/v1", "x").check()
