"""The pass-1 cloud runner against a fake `aws` on PATH: no AWS call, no network, no spend."""
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "tools/cloud/pass1.bsh"
pytestmark = pytest.mark.skipif(shutil.which("bashy") is None, reason="bashy is required to run the Bash# runner")

FAKE_AWS = r'''#!{python}
"""A stand-in for the AWS CLI: answers from a small state directory and records every call."""
import json, os, shutil, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

home = Path(os.environ["FAKE_AWS_DIR"])
args = sys.argv[1:]
with (home / "calls.jsonl").open("a") as log:
    log.write(json.dumps(args) + "\n")
conf = json.loads((home / "conf.json").read_text())
state_file = home / "state.json"
state = json.loads(state_file.read_text()) if state_file.exists() else {{"instance": None, "status_reads": 0}}
def save():
    state_file.write_text(json.dumps(state))
def value(flag):
    return args[args.index(flag) + 1] if flag in args else None
while args and args[0] in ("--region", "--output"):
    args = args[2:]
service, action = args[0], args[1]
text = value("--output") == "text"
if (service, action) == ("sts", "get-caller-identity"):
    print("000000000000")
elif (service, action) == ("ssm", "get-parameter"):
    print("hf-secret" if "--with-decryption" in args else "ami-0fake")
elif (service, action) == ("pricing", "get-products"):
    if conf.get("price") is None:
        sys.exit(255)
    product = {{"terms": {{"OnDemand": {{"a": {{"priceDimensions": {{"b": {{"pricePerUnit": {{"USD": conf["price"]}}}}}}}}}}}}}}
    print(json.dumps({{"PriceList": [json.dumps(product)]}}))
elif (service, action) == ("ec2", "describe-images"):
    print("/dev/sda1")
elif (service, action) == ("ec2", "run-instances"):
    if "--dry-run" in args:
        if conf.get("dry_run_denied"):
            sys.stderr.write("An error occurred (UnauthorizedOperation) when calling the RunInstances operation\n")
        else:
            sys.stderr.write("An error occurred (DryRunOperation) when calling the RunInstances operation: "
                             "Request would have succeeded, but DryRun flag is set.\n")
        sys.exit(254)
    state["instance"] = "running"
    save()
    shutil.copy(value("--user-data").removeprefix("file://"), home / "user-data.sh")
    print(json.dumps({{"Instances": [{{"InstanceId": "i-0fake"}}]}}))
elif (service, action) == ("ec2", "describe-instances"):
    live = state["instance"] in ("pending", "running") or conf.get("preexisting")
    if "--filters" in args:
        print("i-0fake" if live else "")
    elif text:
        print(state["instance"] or "")
    else:
        launched = datetime.now(timezone.utc) - timedelta(seconds=conf.get("age_s", 60))
        print(json.dumps({{"Reservations": [{{"Instances": [{{"InstanceId": "i-0fake",
              "State": {{"Name": conf.get("instance_state") or state["instance"]}},
              "LaunchTime": launched.isoformat(timespec="milliseconds")}}]}}]}}))
elif (service, action) == ("ec2", "terminate-instances"):
    if not conf.get("terminate_stuck"):
        state["instance"] = "terminated"
        save()
    print("{{}}")
elif service == "budgets":
    if action == "describe-budget":
        sys.exit(0 if conf.get("budget_exists") else 255)
    if action == "describe-notifications-for-budget":
        print(json.dumps({{"Notifications": conf.get("notifications", [])}}))
    if action in ("create-budget", "create-notification") and conf.get("alarm_denied"):
        sys.exit(255)
elif (service, action) == ("s3", "cp"):
    src, dst = args[2], args[3]
    store = home / "s3"
    if dst == "-":
        statuses = conf.get("statuses")
        if statuses is not None:
            index = min(state["status_reads"], len(statuses) - 1)
            state["status_reads"] += 1
            save()
            if statuses[index] is None:
                sys.exit(1)
            print(json.dumps(dict(statuses[index], updated=datetime.now(timezone.utc).timestamp())))
        else:
            sys.exit(1)
    elif dst.startswith("s3://"):
        if conf.get("s3_denied"):
            sys.exit(1)
        target = store / dst.removeprefix("s3://")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(src, target)
elif (service, action) == ("s3", "sync"):
    src, dst = args[2], args[3]
    if src.startswith("s3://") and not dst.startswith("s3://"):   # a restore: copy from the fake store
        import fnmatch
        root = home / "s3" / src.removeprefix("s3://")
        if not root.is_dir():
            sys.exit(1)
        excludes = [args[i + 1] for i, a in enumerate(args) if a == "--exclude"]
        for path in sorted(root.rglob("*")):
            rel = path.relative_to(root).as_posix()
            if path.is_file() and not any(fnmatch.fnmatch(rel, p) for p in excludes):
                target = Path(dst) / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target)
elif (service, action) == ("s3", "ls"):
    sys.exit(0 if conf.get("gguf_cached") else 1)
else:
    sys.stderr.write("fake aws: unexpected call: " + " ".join(args) + "\n")
    sys.exit(250)
'''

SITE = {"PASS1_S3_PREFIX": "s3://example-bucket/sprint", "PASS1_INSTANCE_PROFILE": "example-profile",
        "PASS1_TAGS": "example-managed=yes", "PASS1_ALARM_EMAIL": "owner@example.invalid"}


@pytest.fixture
def cloud(tmp_path):
    """Run the runner with the fake aws first on PATH; returns (run, calls, fake_dir)."""
    fake = tmp_path / "fake"
    (fake / "bin").mkdir(parents=True)
    tool = fake / "bin/aws"
    tool.write_text(FAKE_AWS.format(python=sys.executable))
    tool.chmod(0o755)

    def run(*args, conf=None, **env):
        (fake / "conf.json").write_text(json.dumps(dict({"price": "1.861"}, **(conf or {}))))
        full = {k: v for k, v in os.environ.items() if not k.startswith("PASS1_")}
        full.update(SITE, FAKE_AWS_DIR=str(fake), PATH=f"{fake / 'bin'}{os.pathsep}{os.environ['PATH']}",
                    BASHY_HINTS="off", PASS1_POLL_S="0", PASS1_TERMINATE_WAIT_S="0", PASS1_TERMINATE_TRIES="2",
                    PASS1_OUT=str(tmp_path / "out"))
        full.update(env)
        return subprocess.run([str(RUNNER), *args], cwd=ROOT, env=full, capture_output=True, text=True, timeout=120)

    def calls():
        path = fake / "calls.jsonl"
        rows = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        return [row[2:] if row[:1] == ["--region"] else row for row in rows]

    return run, calls, fake


def named(calls, service, action):
    return [c for c in calls if c[:2] == [service, action]]


def test_dry_run_proves_the_launch_and_spends_nothing(cloud):
    run, calls, _ = cloud
    result = run("--dry-run")
    assert result.returncode == 0, result.stderr
    assert "DryRunOperation" in result.stdout and "no spend" in result.stdout
    assert "ONE g6e.xlarge in us-west-2" in result.stdout and "200 GB gp3" in result.stdout
    assert "USD 1.861/h from the pricing API" in result.stdout
    assert "USD 22.69" in result.stdout          # 12 h x (1.861 + 0.03)
    assert "cleared-repos" in result.stdout and "at most 4 passes" in result.stdout
    launches = named(calls(), "ec2", "run-instances")
    assert len(launches) == 1 and "--dry-run" in launches[0]
    launch = launches[0]
    assert launch[launch.index("--instance-type") + 1] == "g6e.xlarge"
    assert launch[launch.index("--count") + 1] == "1"
    assert launch[launch.index("--iam-instance-profile") + 1] == "Name=example-profile"
    assert launch[launch.index("--instance-initiated-shutdown-behavior") + 1] == "terminate"
    volume = json.loads(launch[launch.index("--block-device-mappings") + 1])[0]
    assert volume == {"DeviceName": "/dev/sda1", "Ebs": {"VolumeSize": 200, "VolumeType": "gp3", "DeleteOnTermination": True}}
    tags = json.loads(launch[launch.index("--tag-specifications") + 1])
    assert {t["ResourceType"] for t in tags} == {"instance", "volume"}
    assert all({"Key": "example-managed", "Value": "yes"} in t["Tags"] for t in tags)
    # Nothing that costs or changes anything: no budget, no upload, no sync, no terminate.
    # The one S3 call is a read: is a converted teacher already kept in the private prefix?
    assert [c[:2] for c in calls() if c[0] == "s3"] == [["s3", "ls"]]
    assert {c[0] for c in calls()} <= {"sts", "ssm", "ec2", "pricing", "s3"}
    assert "converted on the instance" in result.stdout
    assert {c[1] for c in calls() if c[0] == "ec2"} == {"describe-images", "run-instances"}


def test_a_kept_teacher_is_reused(cloud):
    run, calls, fake = cloud
    result = run("--dry-run", conf={"gguf_cached": True})
    assert result.returncode == 0, result.stderr
    assert "the GGUF an earlier run converted" in result.stdout
    result = run("--dry-run", conf={"gguf_cached": True}, PASS1_TEACHER_CACHE="0")
    assert "converted on the instance" in result.stdout
    result = run("run", "--go", conf={"gguf_cached": True, "statuses": [{"state": "done"}]})
    assert result.returncode == 0, result.stderr
    boot = (fake / "user-data.sh").read_text()
    assert "export PASS1_TEACHER_GGUF_URL=s3://example-bucket/sprint/models/qwen3-coder-30b-a3b-instruct-b2cff646eb4b-q4_k_m.gguf" in boot


def test_dry_run_reports_a_refused_launch_and_bad_settings(cloud):
    run, calls, _ = cloud
    denied = run("--dry-run", conf={"dry_run_denied": True})
    assert denied.returncode == 2 and "dry run FAILED" in denied.stderr and "UnauthorizedOperation" in denied.stderr
    for env, reason in [({"PASS1_VOLUME_GB": "250"}, "at most 200"), ({"PASS1_SYNC_S": "3600"}, "30 minutes"),
                        ({"PASS1_TAGS": ""}, "management tags"), ({"PASS1_S3_PREFIX": ""}, "private prefix"),
                        ({"PASS1_STOP_USD": "60"}, "above the cap")]:
        refused = run("--dry-run", **env)
        assert refused.returncode == 2 and reason in refused.stderr, (env, refused.stderr)
    fallback = run("--dry-run", conf={"price": None})
    assert fallback.returncode == 0 and "USD 1.861/h from docs/cloud-fallback.md" in fallback.stdout


def test_paid_run_needs_the_go_and_a_free_slot(cloud):
    run, calls, _ = cloud
    refused = run("run")
    assert refused.returncode == 2 and "--go" in refused.stderr and calls() == []
    busy = run("run", "--go", conf={"preexisting": True})
    assert busy.returncode == 2 and "already exists" in busy.stderr
    no_alarm = run("run", "--go", conf={"alarm_denied": True})
    assert no_alarm.returncode == 2 and "not launching" in no_alarm.stderr
    no_bucket = run("run", "--go", conf={"s3_denied": True})
    assert no_bucket.returncode == 2 and "not launching" in no_bucket.stderr
    assert not [c for c in named(calls(), "ec2", "run-instances")]


def test_run_launches_polls_syncs_and_terminates(cloud):
    run, calls, fake = cloud
    statuses = [None, {"state": "setup", "stage": "teacher"}, {"state": "running", "stage": "pretrain"},
                {"state": "done", "stage": "release"}]
    result = run("run", "--go", conf={"statuses": statuses})
    assert result.returncode == 0, result.stdout + result.stderr
    out = result.stdout
    assert out.count("POLL ") == 4 and "run=booting" in out and "stage=pretrain" in out
    assert "STOP complete" in out and "TERMINATED i-0fake" in out and "SUMMARY" in out
    order = [" ".join(c[:2]) for c in calls()]
    launch = order.index("ec2 run-instances")
    assert order.count("ec2 run-instances") == 1
    assert order.index("budgets create-budget") < launch          # the alarm is set before the launch
    assert order.index("s3 cp") < launch                          # so is the frozen source
    assert launch < order.index("s3 sync") < order.index("ec2 terminate-instances")
    budget = named(calls(), "budgets", "create-budget")[0]
    notification = json.loads(budget[budget.index("--notifications-with-subscribers") + 1])[0]
    assert notification["Notification"]["Threshold"] == 40 and notification["Notification"]["ThresholdType"] == "ABSOLUTE_VALUE"
    assert json.loads(budget[budget.index("--budget") + 1])["BudgetLimit"]["Amount"] == "50"
    assert list((fake / "s3/example-bucket/sprint/src").glob("nanopipe-*.tar.gz"))
    boot = (fake / "user-data.sh").read_text()
    assert boot.startswith("#!/bin/bash") and "shutdown -h +" in boot and "pass1.bsh instance" in boot
    assert "PASS1_DEADLINE=" in boot and "owner@example.invalid" not in boot


def test_existing_budget_gets_the_alarm_once(cloud):
    run, calls, _ = cloud
    done = [{"state": "done"}]
    assert run("run", "--go", conf={"statuses": done, "budget_exists": True}).returncode == 0
    assert len(named(calls(), "budgets", "create-notification")) == 1 and not named(calls(), "budgets", "create-budget")
    have = [{"Threshold": 40.0, "ThresholdType": "ABSOLUTE_VALUE"}]
    assert run("run", "--go", conf={"statuses": done, "budget_exists": True, "notifications": have}).returncode == 0
    assert len(named(calls(), "budgets", "create-notification")) == 1


@pytest.mark.parametrize("conf,env,code,reason", [
    ({"statuses": [{"state": "failed", "stage": "sft", "reason": "sft: failed: exit 2"}]}, {}, 3, "stage failure: sft: failed: exit 2"),
    # 21.1 h x USD 1.891/h = USD 39.90 now, USD 40.06 by the next check: stop before it is spent.
    ({"statuses": [{"state": "running", "stage": "pretrain"}], "age_s": 75960}, {"PASS1_WALL_CAP_S": "90000"}, 4, "projected spend USD 40.06 >= USD 40"),
    ({"statuses": [{"state": "running", "stage": "pretrain"}], "age_s": 43260}, {}, 5, "wall cap 43200s"),
    ({"statuses": [{"state": "stopped", "stage": "rlvr", "reason": "rlvr: stopped: run deadline"}]}, {}, 5, "stopped on the instance"),
    ({"statuses": [{"state": "running", "stage": "data"}], "instance_state": "terminated"}, {}, 6, "instance lost"),
    ({"statuses": [None], "age_s": 1500}, {}, 6, "no heartbeat"),
])
def test_every_stop_condition_ends_with_sync_and_terminate(cloud, conf, env, code, reason):
    run, calls, _ = cloud
    result = run("run", "--go", conf=conf, **env)
    assert result.returncode == code, result.stdout + result.stderr
    assert f"STOP {reason}" in result.stdout
    order = [" ".join(c[:2]) for c in calls()]
    assert order.count("ec2 run-instances") == 1
    assert order.index("s3 sync") < order.index("ec2 terminate-instances")
    assert "TERMINATED i-0fake" in result.stdout


def test_spend_below_the_stop_keeps_running(cloud):
    run, calls, _ = cloud
    # 20.9 h: projected USD 39.68, so the run continues to its own end.
    statuses = [{"state": "running", "stage": "release"}, {"state": "done", "stage": "release"}]
    result = run("run", "--go", conf={"statuses": statuses, "age_s": 75240}, PASS1_WALL_CAP_S="90000")
    assert result.returncode == 0 and "projected=USD 39.68" in result.stdout


def test_unconfirmed_termination_is_loud(cloud):
    run, calls, _ = cloud
    result = run("run", "--go", conf={"statuses": [{"state": "done"}], "terminate_stuck": True})
    assert result.returncode == 9
    assert "NOT confirmed terminated" in result.stdout and "terminate it by hand" in result.stdout
    assert len(named(calls(), "ec2", "terminate-instances")) >= 1


def test_poll_shows_the_running_stage_progress(cloud):
    run, calls, fake = cloud
    progress = {"stage": "pretrain", "step": 41200, "total": 91553, "loss": 3.1234, "eta_s": 16812.4}
    statuses = [{"state": "running", "stage": "pretrain", "progress": progress}, {"state": "done", "stage": "release"}]
    result = run("run", "--go", conf={"statuses": statuses})
    assert result.returncode == 0, result.stdout + result.stderr
    poll = [line for line in result.stdout.splitlines() if "POLL " in line]
    assert poll[0].endswith("step=41200/91553 loss=3.123 eta=4h40m") and "stage=pretrain elapsed=" in poll[0]
    assert "step=" not in poll[1]


def test_manual_terminate(cloud):
    run, calls, _ = cloud
    assert "no pass-1 instance" in run("terminate").stdout
    result = run("terminate", conf={"preexisting": True})
    assert result.returncode == 0 and "TERMINATED i-0fake" in result.stdout


# ------------------------------------------------------------------ the chain on the instance

FAKE_NANOPIPE = r'''#!/bin/sh
# Stands in for ./nanopipe on the instance: three stages, behaviour chosen by FAKE_STAGE_<name>.
command=$1; shift
case "$command" in
    stages) echo '{"stages":[{"number":"01","name":"data"},{"number":"03","name":"pretrain"},{"number":"06","name":"sft"}]}' ;;
    run)
        stage=$1
        case "$stage" in data) number=01 ;; pretrain) number=03 ;; sft) number=06 ;; esac
        eval "mode=\${FAKE_STAGE_$stage:-ok}"
        dir=$NANOPIPE_HOME/runs/pass1/$number-$stage
        mkdir -p "$dir"
        echo "$stage PRETRAIN_STEPS=${PRETRAIN_STEPS:-unset}" >> "$NANOPIPE_HOME/ran"
        case "$mode" in
            fail) echo "nanopipe: boom" >&2; exit 2 ;;
            slow) sleep 20 ;;
            progress) trace=$NANOPIPE_HOME/trace/pass1/$number-$stage; mkdir -p "$trace"
                echo '{"stage":"'"$stage"'","step":41200,"total":91553,"loss":3.12,"eta_s":16812,"steps_per_s":2.5,"time":"t"}' > "$trace/progress.json"
                echo "nanopipe: $stage step 41200/91553" >&2
                echo '{"device":"cuda","metrics":{}}' > "$dir/metrics.json"; echo ok > "$dir/DONE" ;;
            cpu) echo '{"device":"cpu","metrics":{}}' > "$dir/metrics.json"; echo ok > "$dir/DONE" ;;
            nodone) echo '{"device":"cuda","metrics":{}}' > "$dir/metrics.json" ;;
            *) echo '{"device":"cuda","metrics":{}}' > "$dir/metrics.json"; echo ok > "$dir/DONE" ;;
        esac ;;
    eval) echo '{"metrics":{"core_score":0.1}}' ;;
esac
'''


@pytest.fixture
def instance(tmp_path, cloud):
    run, calls, fake = cloud
    repo = tmp_path / "repo"
    (repo / "profiles").mkdir(parents=True)
    (repo / "profiles/pass1.env").write_text("DEVICE=cuda\n")
    tool = repo / "nanopipe"
    tool.write_text(FAKE_NANOPIPE)
    tool.chmod(0o755)
    work = tmp_path / "work"

    def chain(deadline_in=600, **env):
        result = run("instance", PASS1_REPO_DIR=str(repo), PASS1_WORK=str(work), PASS1_SETUP="0",
                     PASS1_RUN_ID="pass1-test", PASS1_DEADLINE=str(int(time.time()) + deadline_in),
                     PASS1_RATE="1.891", PASS1_BEAT_S="1", **env)
        status = json.loads((fake / "s3/example-bucket/sprint/runs/pass1-test/status.json").read_text())
        return result, status

    return chain, calls, work


def test_chain_runs_every_stage_with_boundary_evals(instance):
    chain, calls, work = instance
    result, status = chain(PASS1_OVERRIDES="PRETRAIN_STEPS=10")
    assert result.returncode == 0, result.stdout + result.stderr
    assert status["state"] == "done" and status["code_source"] == "cleared-repos"
    rows = [(r["name"], r["kind"], r["rc"], r["result"]) for r in status["stages"]]
    assert rows == [("data", "stage", 0, "ok"), ("pretrain", "stage", 0, "ok"), ("pretrain", "eval", 0, "ok"),
                    ("sft", "stage", 0, "ok"), ("sft", "eval", 0, "ok")]
    assert all("cost_usd" in r and "wall_s" in r for r in status["stages"])
    assert json.loads((work / "evals/03-pretrain.json").read_text())["metrics"]["core_score"] == 0.1
    assert "pretrain PRETRAIN_STEPS=10" in (work / "home/ran").read_text()
    syncs = [c for c in calls() if c[:2] == ["s3", "sync"]]
    assert len([c for c in syncs if c[3].endswith("/runs/pass1-test/home")]) >= 4   # after every stage and at the end
    assert all(c[3].startswith("s3://example-bucket/sprint/runs/pass1-test/") for c in syncs)


@pytest.mark.parametrize("env,state,reason", [
    ({"FAKE_STAGE_pretrain": "fail"}, "failed", "pretrain: failed: exit 2"),
    ({"FAKE_STAGE_pretrain": "slow", "PASS1_CAP_PRETRAIN_S": "1"}, "failed", "pretrain: stopped: exceeded the 1s stage cap"),
    ({"FAKE_STAGE_pretrain": "nodone"}, "failed", "pretrain: failed: exit 0 without DONE and metrics.json"),
    ({"FAKE_STAGE_pretrain": "cpu"}, "failed", "pretrain: failed: the stage ran on the CPU, not CUDA"),
])
def test_chain_stops_at_the_first_non_pass(instance, env, state, reason):
    chain, calls, work = instance
    result, status = chain(**env)
    assert result.returncode == 3
    assert (status["state"], status["reason"]) == (state, reason)
    assert [r["name"] for r in status["stages"]] == ["data", "pretrain"]
    assert "sft" not in (work / "home/ran").read_text()
    assert [c for c in calls() if c[:2] == ["s3", "sync"]]


def test_status_carries_the_running_stage_progress(instance):
    chain, calls, work = instance
    result, status = chain(FAKE_STAGE_sft="progress", PASS1_EVAL_AFTER="none")
    assert result.returncode == 0, result.stdout + result.stderr
    assert status["stage"] == "sft"
    assert status["progress"] == {"stage": "sft", "phase": None, "step": 41200, "total": 91553, "loss": 3.12,
                                  "eta_s": 16812, "steps_per_s": 2.5, "time": "t"}
    assert "step 41200/91553" in (work / "logs/sft.err").read_text()


def test_chain_stops_at_the_run_deadline(instance):
    chain, calls, work = instance
    result, status = chain(deadline_in=6, FAKE_STAGE_pretrain="slow")
    assert result.returncode == 3
    assert status["state"] == "stopped" and "run deadline (wall cap or spend stop)" in status["reason"]
    ran = work / "home/ran"   # on a loaded machine the deadline can pass before the first stage starts
    assert not ran.exists() or "sft" not in ran.read_text()
    assert status["stages"][-1]["rc"] == 124


# ------------------------------------------------------------------ follow-up session (J3/D3): restore + job

JOB = "tools/cloud/jobs/ab-758-759.bsh"
SOURCE_RUN = "pass1-20261130T105030Z-aa97958"


def test_follow_up_settings_are_checked(cloud):
    run, calls, _ = cloud
    root_commit = subprocess.run(["git", "rev-list", "--max-parents=0", "HEAD"], cwd=ROOT, capture_output=True,
                                 text=True, check=True).stdout.split()[0]
    for env, reason in [({"PASS1_RESTORE_FROM": "../other"}, "not a run id"),
                        ({"PASS1_RESTORE_FROM": "pass1 x"}, "not a run id"),
                        ({"PASS1_RESTORE_FROM": "a..b"}, "not a run id"),
                        ({"PASS1_JOB": "/etc/job.bsh"}, "repo-relative"),
                        ({"PASS1_JOB": "tools/../../job.bsh"}, "repo-relative"),
                        ({"PASS1_JOB": "tools/cloud/pass1.sh"}, "repo-relative"),
                        ({"PASS1_JOB": "tools/cloud/jobs/missing.bsh"}, "not in the source"),
                        ({"PASS1_JOB": JOB, "PASS1_COMMIT": root_commit}, "not committed in the frozen source"),
                        ({"PASS1_EXTRAS": "hf;rm -rf"}, "EXTRA[,EXTRA]")]:
        refused = run("--dry-run", **env)
        assert refused.returncode == 2 and reason in refused.stderr, (env, refused.stderr)
    assert not named(calls(), "ec2", "run-instances")


def test_dry_run_prints_the_follow_up_plan(cloud):
    run, calls, fake = cloud
    env = {"PASS1_RESTORE_FROM": SOURCE_RUN, "PASS1_JOB": JOB, "PASS1_EXTRAS": "hf",
           "PASS1_OVERRIDES": "J3_ARMS=default jepa:1,D3_HF=1"}
    result = run("--dry-run", **env)
    assert result.returncode == 0, result.stderr
    out = result.stdout
    assert "DryRunOperation" in out and "follow-up" in out
    assert f"runs/{SOURCE_RUN}/home into NANOPIPE_HOME" in out
    assert f"the job {JOB} instead of the chain" in out and "uv sync --frozen --extra hf" in out
    assert "set by the job" in out and "~9 h" not in out
    # The same calls as a plain dry run: no restore, no sync, nothing that spends.
    assert [c[:2] for c in calls() if c[0] == "s3"] == [["s3", "ls"]]
    assert "follow-up" not in run("--dry-run").stdout
    result = run("run", "--go", conf={"statuses": [{"state": "done"}]}, **env)
    assert result.returncode == 0, result.stderr
    boot = (fake / "user-data.sh").read_text()
    for line in (f"export PASS1_RESTORE_FROM={SOURCE_RUN}", f"export PASS1_JOB={JOB}", "export PASS1_EXTRAS=hf"):
        assert line in boot


TEST_JOB = r'''# a test job: proves the contract pass1.bsh gives a job
progress "step one"
declare -F teacher_up > /dev/null && declare -F teacher_down > /dev/null || exit 7
teacher_up || exit 8
mkdir -p "$PASS1_JOB_OUT" "$PASS1_JOB_SCRATCH"
printf '%s %s %s %s\n' "$NANOPIPE_HOME" "$PASS1_PROFILE" "$PIPELINE" "${J3_ARMS:-unset}" > "$PASS1_JOB_OUT/env.txt"
ls "$NANOPIPE_HOME/runs/pass1" > "$PASS1_JOB_OUT/restored.txt"
exit "${FAKE_JOB_RC:-0}"
'''


@pytest.fixture
def follow_up(instance, tmp_path):
    chain, calls, work = instance
    repo = tmp_path / "repo"
    (repo / "jobs").mkdir()
    (repo / "jobs/test.bsh").write_text(TEST_JOB)
    source = tmp_path / f"fake/s3/example-bucket/sprint/runs/{SOURCE_RUN}/home"
    for rel in ("runs/pass1/05-longctx/DONE", "runs/pass1/06-sft/DONE", "data/pass1/manifest.json"):
        (source / rel).parent.mkdir(parents=True, exist_ok=True)
        (source / rel).write_text("ok\n")
    (source / "nanochat/pass1").mkdir(parents=True)
    (source / "nanochat/pass1/excluded").write_text("x\n")
    return chain, calls, work


def test_job_runs_on_the_restored_home_instead_of_the_chain(follow_up):
    chain, calls, work = follow_up
    result, status = chain(PASS1_RESTORE_FROM=SOURCE_RUN, PASS1_JOB="jobs/test.bsh", PASS1_OVERRIDES="J3_ARMS=default jepa:1")
    assert result.returncode == 0, result.stdout + result.stderr
    assert status["state"] == "done" and status["restored_from"] == SOURCE_RUN and status["job"] == "jobs/test.bsh"
    assert [(r["name"], r["kind"], r["rc"]) for r in status["stages"]] == [("job", "job", 0)]
    assert not (work / "home/ran").exists()                        # the chain did not run
    assert (work / "job/env.txt").read_text().split() == [str(work / "home"), "pass1", "full", "default", "jepa:1"]
    assert (work / "job/restored.txt").read_text().split() == ["05-longctx", "06-sft"]
    assert not (work / "home/nanochat").exists()                   # restored with the original sync's excludes
    assert "RESTORED" in (work / "logs/setup-restore.log").read_text()
    syncs = [c for c in calls() if c[:2] == ["s3", "sync"]]
    assert syncs[0][2] == f"s3://example-bucket/sprint/runs/{SOURCE_RUN}/home" and "nanochat/*" in syncs[0]
    uploads = [c[3] for c in syncs[1:]]
    assert uploads and all(u.startswith("s3://example-bucket/sprint/runs/pass1-test/") for u in uploads)
    assert not [u for u in uploads if u.endswith("/home")]         # the restored home is not uploaded again
    assert [u for u in uploads if u.endswith("/pass1-test/job")]


def test_a_failed_job_or_restore_fails_the_run(follow_up):
    chain, calls, work = follow_up
    result, status = chain(PASS1_RESTORE_FROM=SOURCE_RUN, PASS1_JOB="jobs/test.bsh", FAKE_JOB_RC="3")
    assert result.returncode == 3 and (status["state"], status["reason"]) == ("failed", "job: failed: exit 3")
    result, status = chain(PASS1_RESTORE_FROM="pass1-nothing-here", PASS1_JOB="jobs/test.bsh")
    assert result.returncode == 3 and (status["state"], status["reason"]) == ("failed", "setup: restore")
    assert status["stages"] == []


def tree(path: Path) -> dict:
    return {p.relative_to(path).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
            for p in sorted(path.rglob("*")) if p.is_file() and not p.is_symlink()}


def test_ab_job_end_to_end_on_tiny(cloud, tmp_path):
    """The committed J3/D3 job through `pass1.bsh instance` on a restored tiny home, CPU, offline."""
    run, calls, fake = cloud
    source = fake / f"s3/example-bucket/sprint/runs/{SOURCE_RUN}/home"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SFT_", "INIT_FROM", "NANOPIPE_", "PASS1_", "D3", "J3_"))}
    made = subprocess.run(["./nanopipe", "fixture", "--profile", "tiny"], cwd=ROOT, capture_output=True, text=True,
                          env=dict(env, NANOPIPE_HOME=str(source)))
    assert made.returncode == 0, made.stderr
    work = tmp_path / "work"
    result = run("instance", PASS1_WORK=str(work), PASS1_SETUP="0", PASS1_PROFILE="tiny",
                 PASS1_RUN_ID="pass1-ab", PASS1_DEADLINE=str(int(time.time()) + 900), PASS1_RATE="1.891",
                 PASS1_BEAT_S="1", PASS1_RESTORE_FROM=SOURCE_RUN, PASS1_JOB=JOB,
                 PASS1_OVERRIDES="J3_ARMS=default jepa:1,D3_HF=0,D3_TEACHER=0")
    job_log = (work / "logs/job.out").read_text() + (work / "logs/job.err").read_text() if (work / "logs/job.out").exists() else ""
    assert result.returncode == 0, result.stdout + result.stderr + job_log
    status = json.loads((fake / "s3/example-bucket/sprint/runs/pass1-ab/status.json").read_text())
    assert status["state"] == "done" and status["stages"][0]["name"] == "job"
    out = work / "job"
    rows = [json.loads(line) for line in (out / "wall.jsonl").read_text().splitlines()]
    assert [(r["arm"], r["step"], r["rc"]) for r in rows] == [
        ("j3-default", "sft", 0), ("j3-default", "eval", 0), ("j3-jepa-l1", "sft", 0), ("j3-jepa-l1", "eval", 0),
        ("d3-sft", "decide", 0)]
    assert all(r["wall_s"] >= 0 and r["result"] == "ok" for r in rows)
    # Separate homes and outputs per arm.
    homes = {r["arm"]: Path(r["home"]) for r in rows}
    assert len(set(homes.values())) == 3 and all(h.is_relative_to(work / "job-scratch") for h in homes.values())
    default_sft = json.loads((homes["j3-default"] / "runs/tiny/06-sft/metrics.json").read_text())
    jepa_sft = json.loads((homes["j3-jepa-l1"] / "runs/tiny/06-sft/metrics.json").read_text())
    assert "impl" not in default_sft["metrics"] and jepa_sft["metrics"]["impl"] == "jepa"
    assert jepa_sft["metrics"]["jepa_lambda"] == 1.0 and jepa_sft["metrics"]["jepa_k"] == 0
    for arm in ("j3-default", "j3-jepa-l1"):
        evaluated = json.loads((out / f"evals/{arm}.json").read_text())
        assert evaluated["stage"] == "eval" and evaluated["input"] == str(homes[arm] / "runs/tiny/06-sft")
        assert (out / f"runs/{arm}/06-sft/DONE").read_text() == "ok\n"
    decided = json.loads((out / "evals/d3-sft.json").read_text())
    assert decided["stage"] == "decide" and decided["input"] == str(homes["d3-sft"] / "runs/tiny/06-sft")
    assert json.loads((out / "summary.json").read_text()) == {"failed": []}
    # The restored home is exactly the source run's home: nothing written, nothing added.
    assert tree(work / "home") == tree(source)
    restored_tokenizer = work / "home/tokenizer/tiny/tokenizer.pkl"
    assert (homes["j3-default"] / "tokenizer/tiny/tokenizer.pkl").stat().st_ino == restored_tokenizer.stat().st_ino
    for arm in ("j3-default", "j3-jepa-l1"):   # each SFT arm wrote its own run directory, not the restored one
        assert (homes[arm] / "runs/tiny/06-sft/DONE").stat().st_ino != (work / "home/runs/tiny/06-sft/DONE").stat().st_ino
    assert (work / "home/runs/tiny/06-sft/DONE").read_text() == "fixture\n" and not (work / "home/runs/tiny/06b-decide/metrics.json").exists()
    uploads = [c[3] for c in calls() if c[:2] == ["s3", "sync"]][1:]
    assert not [u for u in uploads if u.endswith("/home")] and [u for u in uploads if u.endswith("/pass1-ab/job")]


def test_ab_job_records_a_failed_arm_and_goes_on(cloud, tmp_path):
    run, calls, fake = cloud
    source = fake / f"s3/example-bucket/sprint/runs/{SOURCE_RUN}/home"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SFT_", "INIT_FROM", "NANOPIPE_", "PASS1_", "D3", "J3_"))}
    assert subprocess.run(["./nanopipe", "fixture", "--profile", "tiny"], cwd=ROOT, capture_output=True,
                          env=dict(env, NANOPIPE_HOME=str(source))).returncode == 0
    work = tmp_path / "work"
    # SFT_JEPA_BATCH=0 is refused by the jepa arm only; D3 still runs after it.
    result = run("instance", PASS1_WORK=str(work), PASS1_SETUP="0", PASS1_PROFILE="tiny",
                 PASS1_RUN_ID="pass1-ab", PASS1_DEADLINE=str(int(time.time()) + 900), PASS1_RATE="1.891",
                 PASS1_BEAT_S="1", PASS1_RESTORE_FROM=SOURCE_RUN, PASS1_JOB=JOB,
                 PASS1_OVERRIDES="J3_ARMS=jepa:2,SFT_JEPA_BATCH=0,D3_HF=0,D3_TEACHER=0")
    assert result.returncode == 3
    status = json.loads((fake / "s3/example-bucket/sprint/runs/pass1-ab/status.json").read_text())
    assert (status["state"], status["reason"]) == ("failed", "job: failed: exit 1")
    rows = [json.loads(line) for line in (work / "job/wall.jsonl").read_text().splitlines()]
    assert [(r["arm"], r["step"], r["rc"] != 0) for r in rows] == [("j3-jepa-l2", "sft", True), ("d3-sft", "decide", False)]
    assert json.loads((work / "job/summary.json").read_text())["failed"] == ["j3-jepa-l2 sft: failed: exit 2"]
    assert (work / "job/evals/d3-sft.json").is_file() and not (work / "job/evals/j3-jepa-l2.json").exists()
