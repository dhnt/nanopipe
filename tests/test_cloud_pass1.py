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
        kept = store / src.removeprefix("s3://")
        if not (src.endswith("/status.json") and statuses is not None):   # any other key: the fake store
            if not kept.is_file():
                sys.exit(1)
            sys.stdout.write(kept.read_text())
        elif statuses is not None:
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
elif (service, action) == ("s3", "rm"):
    (home / "s3" / args[2].removeprefix("s3://")).unlink(missing_ok=True)
elif (service, action) == ("s3", "ls") and "--recursive" in args:
    root = home / "s3"
    under = root / args[2].removeprefix("s3://")
    rows = sorted(p for p in under.rglob("*") if p.is_file()) if under.is_dir() else []
    if not rows:
        sys.exit(1)
    for path in rows:   # date time size key (the key relative to the bucket)
        rel = path.relative_to(root).as_posix().split("/", 1)[1]
        print(f"2026-11-30 12:00:00 {{path.stat().st_size:>10}} {{rel}}")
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

    def run(*args, conf=None, background=False, **env):
        (fake / "conf.json").write_text(json.dumps(dict({"price": "1.861"}, **(conf or {}))))
        full = {k: v for k, v in os.environ.items() if not k.startswith("PASS1_")}
        full.update(SITE, FAKE_AWS_DIR=str(fake), PATH=f"{fake / 'bin'}{os.pathsep}{os.environ['PATH']}",
                    BASHY_HINTS="off", PASS1_POLL_S="0", PASS1_TERMINATE_WAIT_S="0", PASS1_TERMINATE_TRIES="2",
                    PASS1_OUT=str(tmp_path / "out"))
        full.update(env)
        if background:
            return subprocess.Popen([str(RUNNER), *args], cwd=ROOT, env=full, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True)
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
# Stands in for ./nanopipe on the instance: three stages, behaviour chosen by FAKE_STAGE_<name>, and the P3
# control verbs (pause/resume/stop/status/eta) over a state file and the control file of the P3 interface.
command=$1; shift
argv="$*"
stage=${1:-}
case "$stage" in data) number=01 ;; pretrain) number=03 ;; sft) number=06 ;; *) number=00 ;; esac
dir=$NANOPIPE_HOME/runs/pass1/$number-$stage
trace=$NANOPIPE_HOME/trace/pass1/$number-$stage
finish() { mkdir -p "$dir" "$trace"; echo '{"device":"cuda","metrics":{}}' > "$dir/metrics.json"; echo ok > "$dir/DONE"; echo done > "$trace/state"; }
answer() { echo "$command $argv" >> "$NANOPIPE_HOME/verbs"; echo '{"ok":true,"stage":"'"$stage"'","state":"'"$1"'","message":"'"$2"'"}'; }
case "$command" in
    stages) echo '{"stages":[{"number":"01","name":"data"},{"number":"03","name":"pretrain"},{"number":"06","name":"sft"}]}' ;;
    eta) [ -z "${FAKE_ETA:-}" ] || echo "$FAKE_ETA" ;;
    status) echo '{"stages":[{"stage":"'"$stage"'","state":"'"$(cat "$trace/state" 2>/dev/null || echo pending)"'"}]}' ;;
    pause|stop|resume) echo "$command $argv" >> "$NANOPIPE_HOME/verbs.all"
        echo "$command PIPELINE=${PIPELINE:-unset}" >> "$NANOPIPE_HOME/verbs.env" ;;
esac
case "$command" in
    pause) [ "$(cat "$trace/state" 2>/dev/null)" = running ] || exit 3
        echo pause > "$trace/control"; answer pausing "pausing $stage" ;;
    stop) [ "$(cat "$trace/state" 2>/dev/null)" = running ] || exit 3
        echo stop > "$trace/control"; answer stopping "stopping $stage" ;;
    resume) [ "$(cat "$trace/state" 2>/dev/null)" = paused ] || exit 4
        rm -f "$trace/control"; echo running > "$trace/state"
        ( sleep "${FAKE_RESUMED_S:-1}"; finish ) > /dev/null 2>&1 < /dev/null &
        answer running "resumed $stage from its resume point" ;;
    run)
        eval "mode=\${FAKE_STAGE_$stage:-ok}"
        mkdir -p "$dir"
        echo "$stage PRETRAIN_STEPS=${PRETRAIN_STEPS:-unset}" >> "$NANOPIPE_HOME/ran"
        case "$mode" in
            fail) echo "nanopipe: boom" >&2; exit 2 ;;
            slow) sleep "${FAKE_SLOW_S:-20}"; finish ;;
            pausable) mkdir -p "$trace"; rm -f "$trace/control"; echo running > "$trace/state"
                i=0
                while [ "$i" -lt 120 ]; do
                    case "$(cat "$trace/control" 2>/dev/null)" in
                        pause) echo paused > "$trace/state"; exit 75 ;;
                        stop) echo stopped > "$trace/state"; exit 76 ;;
                    esac
                    sleep 0.25; i=$((i + 1))
                done
                finish ;;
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

    def start(deadline_in=600, **env):
        """The same in the background, for tests that steer it while it runs."""
        return run("instance", PASS1_REPO_DIR=str(repo), PASS1_WORK=str(work), PASS1_SETUP="0",
                   PASS1_RUN_ID="pass1-test", PASS1_DEADLINE=str(int(time.time()) + deadline_in),
                   PASS1_RATE="1.891", PASS1_BEAT_S="1", background=True, **env)

    chain.start = start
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


# ------------------------------------------------------------------ P4: inspect and steer a run (no SSH)

RUN_PREFIX = "s3/example-bucket/sprint/runs/pass1-test"


def put(fake: Path, rel: str, value) -> Path:
    path = fake / RUN_PREFIX / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value if isinstance(value, str) else json.dumps(value))
    return path


def test_help_documents_the_inspect_and_control_verbs(cloud):
    run, calls, _ = cloud
    out = run("--help").stdout
    for verb in ("status RUN_ID [--json]", "logs RUN_ID STAGE [--trace]", "pause|resume|stop RUN_ID [--stage S]",
                 "control.json", "exits 75", "(exit 76)", "eta=<likely> latest=<latest>", "terminate every instance"):
        assert verb in out, verb
    assert calls() == []


def test_control_verbs_write_the_control_key(cloud):
    run, calls, fake = cloud
    put(fake, "status.json", {"run_id": "pass1-test", "state": "running", "stage": "pretrain"})
    result = run("pause", "pass1-test", "--stage", "pretrain", PASS1_BY="agent-a")
    assert result.returncode == 0, result.stderr
    assert "CONTROL pause pretrain requested for run pass1-test" in result.stdout
    control = json.loads((fake / RUN_PREFIX / "control.json").read_text())
    assert control["action"] == "pause" and control["stage"] == "pretrain" and control["by"] == "agent-a"
    datetime.strptime(control["at"], "%Y-%m-%dT%H:%M:%SZ")
    assert run("stop", "pass1-test").returncode == 0     # replaces the earlier request; no stage = the running one
    assert json.loads((fake / RUN_PREFIX / "control.json").read_text()).keys() == {"action", "at", "by"}
    assert run("resume", "pass1-test", "--stage=pretrain").returncode == 0
    assert json.loads((fake / RUN_PREFIX / "control.json").read_text())["action"] == "resume"
    # Usage errors exit 2 before any AWS call; no run or an ended run exit 3.
    before = len(calls())
    for args, reason in [(("pause",), "missing RUN_ID"), (("stop", "../x"), "not a run id"),
                         (("pause", "pass1-test", "--stage", "Bad Stage"), "not a stage name"),
                         (("resume", "pass1-test", "--force"), "unknown option"), (("pause", "a", "b"), "one RUN_ID"),
                         (("status", "pass1-test", "--yaml"), "unknown option"), (("logs", "pass1-test"), "usage")]:
        refused = run(*args)
        assert refused.returncode == 2 and reason in refused.stderr, (args, refused.stderr)
    assert len(calls()) == before
    missing = run("stop", "pass1-other")
    assert missing.returncode == 3 and "no status for run pass1-other" in missing.stderr
    put(fake, "status.json", {"run_id": "pass1-test", "state": "done", "stage": "release"})
    (fake / RUN_PREFIX / "control.json").unlink()
    ended = run("pause", "pass1-test")
    assert ended.returncode == 3 and "has ended (state done)" in ended.stderr
    assert not (fake / RUN_PREFIX / "control.json").exists()
    assert {c[0] for c in calls()} == {"s3"} and not named(calls(), "ec2", "terminate-instances")


def test_status_prints_state_progress_spend_and_eta(cloud):
    run, calls, fake = cloud
    status = {"run_id": "pass1-test", "state": "paused", "stage": "pretrain", "reason": "", "updated": time.time() - 30,
              "progress": {"stage": "pretrain", "step": 41200, "total": 91553, "loss": 3.1234, "eta_s": 16812.4},
              "spend": {"rate_usd_h": 1.891, "elapsed_s": 7200, "spent_usd": 3.78,
                        "projected_usd": {"likely": 12.61, "latest": 22.69}, "stop_usd": 40},
              "eta": {"likely": "2026-11-30T21:05:00Z", "latest": "2026-12-01T03:00:00Z", "deadline": "2026-12-01T03:00:00Z",
                      "basis": "nanopipe eta", "beyond_deadline": False},
              "controls": [{"at": "2026-11-30T12:00:00Z", "action": "pause", "stage": "pretrain", "by": "agent-a", "rc": 0,
                            "note": "pausing pretrain"}]}
    put(fake, "status.json", status)
    result = run("status", "pass1-test")
    assert result.returncode == 0, result.stderr
    out = result.stdout
    assert "state=paused  stage=pretrain" in out
    assert "progress  step=41200/91553 loss=3.123 eta=4h40m" in out
    assert "spend     USD 3.78 after 7200s at USD 1.891/h; projected USD 12.61 at the likely finish, USD 22.69 at the latest (stop USD 40)" in out
    assert "eta       likely 2026-11-30T21:05:00Z  latest 2026-12-01T03:00:00Z" in out and "BEYOND" not in out
    assert "control   last: pause pretrain at 2026-11-30T12:00:00Z by agent-a: rc=0 pausing pretrain" in out
    as_json = run("status", "pass1-test", "--json")
    assert as_json.returncode == 0 and json.loads(as_json.stdout)["eta"] == status["eta"]
    put(fake, "status.json", {"run_id": "pass1-test", "state": "setup", "stage": "boot"})   # an older or early status
    early = run("status", "pass1-test").stdout
    assert "progress  -" in early and "spend     -" in early and "eta       -" in early
    missing = run("status", "pass1-other")
    assert missing.returncode == 3 and "no status" in missing.stderr


def test_logs_reads_the_synced_log_and_trace(cloud):
    run, calls, fake = cloud
    put(fake, "logs/pretrain.out", "out line\n")
    put(fake, "logs/pretrain.err", "nanopipe: pretrain step 41200/91553\n")
    put(fake, "logs/run.log", "STAGE pretrain start\n")
    put(fake, "home/trace/pass1/03-pretrain/trace.jsonl", '{"event":"start"}\n')
    put(fake, "home/trace/pass1/03-pretrain/progress.json", "{}")
    put(fake, "home/trace/pass1/13-pretrain-x/trace.jsonl", '{"event":"other"}\n')
    logs = run("logs", "pass1-test", "pretrain")
    assert logs.returncode == 0, logs.stderr
    assert "== logs/pretrain.out ==\nout line" in logs.stdout and "step 41200/91553" in logs.stdout
    assert "STAGE pretrain start" in run("logs", "pass1-test", "run").stdout
    trace = run("logs", "pass1-test", "pretrain", "--trace")
    assert trace.returncode == 0, trace.stderr
    assert trace.stdout == '== home/trace/pass1/03-pretrain/trace.jsonl ==\n{"event":"start"}\n'
    assert run("logs", "pass1-test", "sft").returncode == 3
    assert run("logs", "pass1-test", "sft", "--trace").returncode == 3


def test_poll_shows_a_paused_run_and_the_run_eta(cloud):
    run, calls, fake = cloud
    eta = {"likely": "2026-11-30T21:05:00Z", "latest": "2026-12-01T03:00:00Z"}
    statuses = [{"state": "paused", "stage": "pretrain", "eta": eta}, {"state": "done", "stage": "release"}]
    result = run("run", "--go", conf={"statuses": statuses})
    assert result.returncode == 0, result.stdout + result.stderr
    poll = [line for line in result.stdout.splitlines() if "POLL " in line]
    assert "run=paused stage=pretrain" in poll[0]
    assert poll[0].endswith("eta=2026-11-30T21:05:00Z latest=2026-12-01T03:00:00Z")
    assert "latest=" not in poll[1]


@pytest.mark.parametrize("conf,env,code,reason", [
    ({"statuses": [{"state": "paused", "stage": "pretrain"}], "age_s": 75960}, {"PASS1_WALL_CAP_S": "90000"}, 4,
     "projected spend USD 40.06 >= USD 40"),
    ({"statuses": [{"state": "paused", "stage": "pretrain"}], "age_s": 43260}, {}, 5, "wall cap 43200s"),
    ({"statuses": [{"state": "stopped", "stage": "pretrain", "reason": "pretrain: stopped: by control"}]}, {}, 5,
     "stopped on the instance: pretrain: stopped: by control"),
])
def test_a_paused_run_still_counts_against_the_stops(cloud, conf, env, code, reason):
    run, calls, _ = cloud
    result = run("run", "--go", conf=conf, **env)
    assert result.returncode == code, result.stdout + result.stderr
    assert f"STOP {reason}" in result.stdout and "TERMINATED i-0fake" in result.stdout


def wait_for(check, timeout=60.0, what="condition"):
    end = time.time() + timeout
    while time.time() < end:
        value = check()
        if value:
            return value
        time.sleep(0.2)
    raise AssertionError(f"timed out waiting for {what}")


def remote_status(fake: Path) -> dict:
    try:
        return json.loads((fake / RUN_PREFIX / "status.json").read_text())
    except (OSError, ValueError):
        return {}


def stage_state(work: Path, stage="03-pretrain") -> str:
    path = work / f"home/trace/pass1/{stage}/state"
    return path.read_text().strip() if path.exists() else ""


@pytest.fixture
def steered(instance, tmp_path):
    chain, calls, work = instance
    return chain, calls, work, tmp_path / "fake"


def finished(proc, timeout=90):
    out, err = proc.communicate(timeout=timeout)
    return proc.returncode, out + err


def test_heartbeat_pauses_and_resumes_the_chain(steered):
    chain, calls, work, fake = steered
    proc = chain.start(FAKE_STAGE_pretrain="pausable", PASS1_EVAL_AFTER="none")
    try:
        wait_for(lambda: stage_state(work) == "running", what="pretrain running")
        put(fake, "control.json", {"action": "pause", "at": "2026-11-30T12:00:00Z", "by": "agent-a"})
        paused = wait_for(lambda: (s := remote_status(fake)).get("state") == "paused" and s, what="status paused")
        assert paused["stage"] == "pretrain" and not (fake / RUN_PREFIX / "control.json").exists()
        assert paused["controls"][0] | {"at": None} == {"at": None, "action": "pause", "stage": "pretrain", "by": "agent-a",
                                                     "requested_at": "2026-11-30T12:00:00Z", "rc": 0, "note": "pausing pretrain"}
        time.sleep(2)                                   # it waits: nothing advances while paused
        assert remote_status(fake)["state"] == "paused" and "sft" not in (work / "home/ran").read_text()
        put(fake, "control.json", {"action": "resume", "at": "2026-11-30T12:05:00Z", "by": "agent-a"})
        code, output = finished(proc)
    finally:
        proc.kill()
    assert code == 0, output
    status = remote_status(fake)
    assert status["state"] == "done"
    assert [(r["name"], r["rc"], r["result"]) for r in status["stages"]] == [("data", 0, "ok"), ("pretrain", 0, "ok"), ("sft", 0, "ok")]
    assert [(c["action"], c["rc"]) for c in status["controls"]] == [("pause", 0), ("resume", 0)]
    log = (work / "logs/run.log").read_text()
    assert "CONTROL pause pretrain rc=0 by agent-a" in log and "CONTROL resume pretrain rc=0" in log
    assert "STAGE pretrain paused" in log and "STAGE pretrain resumed" in log
    assert (work / "home/verbs").read_text().split("\n")[:2] == ["pause pretrain --json --profile pass1",
                                                                "resume pretrain --json --profile pass1"]
    # The heartbeat forks before chain() exports the run settings; control verbs load the chain's snapshot.
    assert "PIPELINE=unset" not in (work / "home/verbs.env").read_text()
    assert (work / "run.env").stat().st_mode & 0o077 == 0


def test_stop_ends_the_chain_gracefully(steered):
    chain, calls, work, fake = steered
    proc = chain.start(FAKE_STAGE_pretrain="pausable")
    try:
        wait_for(lambda: stage_state(work) == "running", what="pretrain running")
        put(fake, "control.json", {"action": "stop", "stage": "pretrain", "at": "2026-11-30T12:00:00Z", "by": "agent-b"})
        code, output = finished(proc)
    finally:
        proc.kill()
    assert code == 3, output
    status = remote_status(fake)
    assert (status["state"], status["reason"]) == ("stopped", "pretrain: stopped: by control")
    assert [(r["name"], r["rc"]) for r in status["stages"]] == [("data", 0), ("pretrain", 76)]
    assert "sft" not in (work / "home/ran").read_text()
    assert status["controls"][0]["action"] == "stop" and status["controls"][0]["rc"] == 0
    syncs = [c for c in calls() if c[:2] == ["s3", "sync"]]
    assert [c for c in syncs if c[3].endswith("/runs/pass1-test/home")]          # the artifacts synced at the end


def test_stop_while_paused_and_the_deadline_while_paused(steered):
    chain, calls, work, fake = steered
    proc = chain.start(FAKE_STAGE_pretrain="pausable")
    try:
        wait_for(lambda: stage_state(work) == "running", what="pretrain running")
        put(fake, "control.json", {"action": "pause"})
        wait_for(lambda: remote_status(fake).get("state") == "paused", what="status paused")
        put(fake, "control.json", {"action": "stop"})
        code, output = finished(proc)
    finally:
        proc.kill()
    assert code == 3, output
    status = remote_status(fake)
    assert (status["state"], status["reason"]) == ("stopped", "pretrain: stopped: by control")
    # The stage was not running, so nanopipe stop said so; the chain still ends at once.
    assert status["controls"][1]["action"] == "stop" and "next step boundary" in status["controls"][1]["note"]
    # Paused with no resume: the run deadline (wall cap or spend stop) still ends it.
    proc = chain.start(deadline_in=8, FAKE_STAGE_pretrain="pausable")
    try:
        wait_for(lambda: stage_state(work) == "running", what="pretrain running")
        put(fake, "control.json", {"action": "pause"})
        code, output = finished(proc)
    finally:
        proc.kill()
    assert code == 3, output
    status = remote_status(fake)
    assert status["state"] == "stopped" and status["reason"] == "pretrain: stopped: run deadline (wall cap or spend stop)"
    assert "stop pretrain --now --json --profile pass1" in (work / "home/verbs.all").read_text()


def test_a_refused_control_is_recorded_and_the_run_goes_on(steered):
    chain, calls, work, fake = steered
    proc = chain.start(FAKE_STAGE_pretrain="slow", FAKE_SLOW_S="4", PASS1_EVAL_AFTER="none")
    try:
        wait_for(lambda: "pretrain" in ((work / "home/ran").read_text() if (work / "home/ran").exists() else ""), what="pretrain")
        put(fake, "control.json", {"action": "explode"})
        wait_for(lambda: remote_status(fake).get("controls"), what="the control recorded")
        put(fake, "control.json", {"action": "resume"})               # pretrain is running, not paused
        code, output = finished(proc)
    finally:
        proc.kill()
    assert code == 0, output
    controls = remote_status(fake)["controls"]
    assert (controls[0]["rc"], controls[0]["note"]) == (2, "refused: unknown action 'explode'")
    assert controls[1]["action"] == "resume" and controls[1]["rc"] == 4


def test_status_carries_the_run_eta_capped_at_the_deadline(steered):
    chain, calls, work, fake = steered
    started = int(time.time()) - 3600
    within = json.dumps({"likely": "2099-01-01T00:00:00Z", "remaining_s": {"likely": 100, "latest": 200},
                         "stages": [{"stage": "pretrain", "likely_s": 100, "latest_s": 200, "basis": "measured"}]})
    proc = chain.start(FAKE_STAGE_pretrain="slow", FAKE_SLOW_S="4", FAKE_ETA=within, PASS1_STARTED=str(started))
    try:
        status = wait_for(lambda: (s := remote_status(fake)).get("eta", {}).get("basis") == "nanopipe eta" and s, what="eta")
    finally:
        proc.kill()
    eta, spend = status["eta"], status["spend"]
    likely = datetime.strptime(eta["likely"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
    assert abs(likely - (status["updated"] + 100)) <= 2 and eta["remaining_s"]["latest"] in range(198, 201)
    assert eta["beyond_deadline"] is False and eta["stages"][0]["basis"] == "measured"
    assert spend["rate_usd_h"] == 1.891 and spend["stop_usd"] == 40 and 3599 <= spend["elapsed_s"] <= 3700
    assert abs(spend["spent_usd"] - 1.891 * spend["elapsed_s"] / 3600) <= 0.01
    assert abs(spend["projected_usd"]["likely"] - 1.891 * (spend["elapsed_s"] + 100) / 3600) <= 0.01
    # A chain ETA past the run deadline: both finishes are capped at it and flagged.
    beyond = json.dumps({"likely": "2099-01-01T00:00:00Z", "latest": "2099-01-02T00:00:00.123+00:00"})
    (fake / RUN_PREFIX / "status.json").unlink()
    proc = chain.start(deadline_in=600, FAKE_STAGE_pretrain="slow", FAKE_SLOW_S="4", FAKE_ETA=beyond)
    try:
        status = wait_for(lambda: (s := remote_status(fake)).get("eta", {}).get("basis") == "nanopipe eta" and s, what="eta")
    finally:
        proc.kill()
    eta = status["eta"]
    assert eta["beyond_deadline"] is True and eta["latest"] == eta["deadline"] == eta["likely"]
    assert 590 <= eta["remaining_s"]["latest"] <= 600


JOB_STEERED = r'''# a test job: reports its own ETA, then runs until stopped
eta 120 600
sleep 60
'''


def test_a_job_reports_its_own_eta_and_can_be_stopped(follow_up, tmp_path):
    chain, calls, work = follow_up
    fake = tmp_path / "fake"
    (tmp_path / "repo/jobs/steered.bsh").write_text(JOB_STEERED)
    proc = chain.start(PASS1_RESTORE_FROM=SOURCE_RUN, PASS1_JOB="jobs/steered.bsh")
    try:
        status = wait_for(lambda: (s := remote_status(fake)).get("eta", {}).get("basis") == "job" and s, what="job eta")
        assert status["eta"]["remaining_s"]["likely"] in range(110, 121) and status["eta"]["remaining_s"]["latest"] in range(590, 601)
        put(fake, "control.json", {"action": "pause"})
        wait_for(lambda: remote_status(fake).get("controls"), what="pause refused")
        put(fake, "control.json", {"action": "stop"})
        code, output = finished(proc, timeout=60)
    finally:
        proc.kill()
    assert code == 3, output
    status = remote_status(fake)
    assert (status["state"], status["reason"]) == ("stopped", "job: stopped: by control")
    assert [(c["action"], c["rc"]) for c in status["controls"]] == [("pause", 2), ("stop", 0)]
    assert "a job cannot be paused" in status["controls"][0]["note"]


def test_a_restored_chain_continues_after_the_stages_already_done(follow_up, tmp_path):
    # S758 P1 (2026-11-30): the pass-1 run failed in longctx after 8.8 h of pretrain; a fix must not redo
    # pretrain. A chain on a restored home skips each stage that finished there and runs the rest.
    chain, calls, work = follow_up
    source = tmp_path / f"fake/s3/example-bucket/sprint/runs/{SOURCE_RUN}/home/runs/pass1/01-data"
    source.mkdir(parents=True, exist_ok=True)
    (source / "DONE").write_text("ok\n")
    (source / "metrics.json").write_text('{"device":"cuda","metrics":{}}\n')
    result, status = chain(PASS1_RESTORE_FROM=SOURCE_RUN)
    assert result.returncode == 0, result.stdout + result.stderr
    assert status["state"] == "done" and status["restored_from"] == SOURCE_RUN
    stages = [(r["name"], r["kind"], r["rc"], r["result"]) for r in status["stages"] if r["kind"] == "stage"]
    assert stages[0] == ("data", "stage", 0, f"done in {SOURCE_RUN}")
    assert [s[0] for s in stages] == ["data", "pretrain", "sft"]
    ran = (work / "home/ran").read_text()
    assert "data" not in ran.split() and "pretrain" in ran and "sft" in ran
    assert f"STAGE data skipped: done in {SOURCE_RUN}" in (work / "logs/run.log").read_text()


# ------------------------------------------------------------------ S758 P9: job-mode progress and ETA

JOB_PROGRESS = r'''# a test job: an arm's step writes its live progress in its own home under the job scratch
trace=$PASS1_JOB_SCRATCH/j3-default/home/trace/pass1/06-sft
mkdir -p "$trace"
echo '{"stage":"sft","step":3,"total":9,"eta_s":60,"time":"live"}' > "$trace/progress.json"
'''


def test_a_stale_restored_progress_loses_to_the_jobs_newer_one(follow_up, tmp_path):
    # S758 P9 (2026-11-30): in job mode status showed the restored home's last eval (7/7, eta 0) while an arm's eval
    # had about 20 min left. The restored file keeps its old mtime (cp -al, synced with it); the job's file wins.
    chain, calls, work = follow_up
    (tmp_path / "repo/jobs/progress.bsh").write_text(JOB_PROGRESS)
    stale = tmp_path / f"fake/s3/example-bucket/sprint/runs/{SOURCE_RUN}/home/trace/pass1/00-eval/progress.json"
    stale.parent.mkdir(parents=True)
    stale.write_text('{"stage":"eval","step":7,"total":7,"eta_s":0,"time":"stale"}')
    os.utime(stale, (time.time() - 86400, time.time() - 86400))
    result, status = chain(PASS1_RESTORE_FROM=SOURCE_RUN, PASS1_JOB="jobs/progress.bsh")
    assert result.returncode == 0, result.stdout + result.stderr
    assert (work / "home/trace/pass1/00-eval/progress.json").is_file()   # restored, and still there
    assert status["progress"]["time"] == "live" and (status["progress"]["step"], status["progress"]["total"]) == (3, 9)


STUB_NANOPIPE = r'''#!/bin/sh
# nanopipe stand-in for the A/B job: the default SFT takes a second, a jepa SFT and the hf decide fail
case "$1 $2" in
    "run sft") [ -z "${SFT_IMPL:-}" ] || exit 2; sleep 1; dir=$NANOPIPE_HOME/runs/pass1/06-sft ;;
    "run decide") [ -z "${INIT_FROM:-}" ] || exit 2; dir=$NANOPIPE_HOME/runs/pass1/06b-decide ;;
    eval*) echo '{"metrics":{}}'; exit 0 ;;
    *) exit 9 ;;
esac
mkdir -p "$dir" && echo '{"device":"cpu","metrics":{}}' > "$dir/metrics.json" && echo ok > "$dir/DONE"
'''


def test_ab_job_reports_its_eta_from_measured_walls_and_defaults(tmp_path):
    # S758 P9: the A/B job calls `eta LIKELY LATEST` at the start and after every step: each step left counts the
    # mean wall of the passed steps of its kind, else the default (sft 120, eval 1550, decide 600); LATEST = 1.5 x.
    home, repo = tmp_path / "home", tmp_path / "repo"
    for rel in ("runs/pass1/05-longctx", "runs/pass1/06-sft"):
        (home / rel).mkdir(parents=True)
    repo.mkdir()
    (repo / "nanopipe").write_text(STUB_NANOPIPE)
    (repo / "nanopipe").chmod(0o755)
    log, out = tmp_path / "eta.log", tmp_path / "out"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SFT_", "INIT_FROM", "NANOPIPE_", "PASS1_", "D3", "J3_", "AB_"))}
    env.update(NANOPIPE_HOME=str(home), PASS1_JOB_OUT=str(out), PASS1_JOB_SCRATCH=str(tmp_path / "scratch"),
               J3_ARMS="default jepa:1", D3_TEACHER="0", BASHY_HINTS="off", ETA_LOG=str(log))
    script = f'eta() {{ echo "$*" >> "$ETA_LOG"; }}; source {ROOT / JOB}'
    result = subprocess.run(["bashy", "--bashsharp", "-c", script], cwd=repo, capture_output=True, text=True, env=env)
    assert result.returncode == 1, result.stdout + result.stderr   # the jepa SFT and the hf decide failed
    rows = {(r["arm"], r["step"]): r for r in map(json.loads, (out / "wall.jsonl").read_text().splitlines())}
    assert [(k, r["rc"] == 0) for k, r in rows.items()] == [
        (("j3-default", "sft"), True), (("j3-default", "eval"), True), (("j3-jepa-l1", "sft"), False),
        (("d3-sft", "decide"), True), (("d3-qwen3-0.6b", "decide"), False)]
    sft, ev, decide = (rows[k]["wall_s"] for k in (("j3-default", "sft"), ("j3-default", "eval"), ("d3-sft", "decide")))
    assert sft >= 1
    likely = [2 * 120 + 2 * 1550 + 2 * 600,   # start: defaults only
              sft + 2 * 1550 + 2 * 600,       # default sft passed: its wall replaces the sft default
              sft + ev + 2 * 600,             # default eval passed
              ev + 2 * 600,                   # jepa sft failed: not a measurement, one sft fewer
              2 * 600,                        # its eval will not run
              decide,                         # decide on our SFT passed
              0,                              # the hf decide failed
              0]                              # done
    assert [tuple(map(int, line.split())) for line in log.read_text().splitlines()] == [(n, n * 3 // 2) for n in likely]


# ------------------------------------------------------------------ S758 P10: the console follows a cloud run

JOB_STEPS = r'''# a test job: declares its steps and reports them through the runner
job_steps "a sft" "a eval" "b sft"
cp "$PASS1_WORK/job.steps" "$PASS1_JOB_OUT/plan.json"
job_step "a sft" running
job_step "a sft" done 4
job_step "a eval" failed 2
job_step "b sft" skipped
job_step "extra" running
'''


def test_a_job_publishes_its_steps_in_status(follow_up, tmp_path):
    chain, calls, work = follow_up
    (tmp_path / "repo/jobs/steps.bsh").write_text(JOB_STEPS)
    result, status = chain(PASS1_RESTORE_FROM=SOURCE_RUN, PASS1_JOB="jobs/steps.bsh")
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads((work / "job/plan.json").read_text()) == [
        {"name": n, "state": "pending", "wall_s": None} for n in ("a sft", "a eval", "b sft")]
    steps = {s["name"]: s for s in status["steps"]}
    assert list(steps) == ["a sft", "a eval", "b sft", "extra"]
    assert [(s["state"], s["wall_s"]) for s in list(steps.values())[:3]] == [("done", 4), ("failed", 2), ("skipped", None)]
    assert steps["extra"]["state"] == "running" and steps["extra"]["wall_s"] >= 0   # elapsed since it started
    assert status["beat_s"] == 1 and "plan" not in status


def test_the_chain_publishes_its_plan(instance):
    chain, calls, work = instance
    result, status = chain()
    assert result.returncode == 0, result.stdout + result.stderr
    assert status["plan"] == ["data", "pretrain", "sft"] and "steps" not in status


def test_ab_job_declares_and_reports_its_steps(tmp_path):
    # Through the runner's own `pass1.bsh job` (job_steps / job_step), with the stub nanopipe of the ETA test.
    repo, work = tmp_path / "repo", tmp_path / "work"
    (repo / "profiles").mkdir(parents=True)
    (repo / "profiles/pass1.env").write_text("DEVICE=cpu\n")
    (repo / JOB).parent.mkdir(parents=True)
    shutil.copy(ROOT / JOB, repo / JOB)
    (repo / "nanopipe").write_text(STUB_NANOPIPE)
    (repo / "nanopipe").chmod(0o755)
    for rel in ("runs/pass1/05-longctx", "runs/pass1/06-sft"):
        (work / "home" / rel).mkdir(parents=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SFT_", "INIT_FROM", "NANOPIPE_", "PASS1_", "D3", "J3_", "AB_"))}
    env.update(PASS1_REPO_DIR=str(repo), PASS1_WORK=str(work), PASS1_JOB=JOB, BASHY_HINTS="off",
               PASS1_OVERRIDES="J3_ARMS=default jepa:1,D3_TEACHER=0")
    result = subprocess.run([str(RUNNER), "job"], cwd=repo, capture_output=True, text=True, env=env, timeout=120)
    assert result.returncode == 1, result.stdout + result.stderr   # the jepa SFT and the hf decide fail
    steps = json.loads((work / "job.steps").read_text())
    assert [(s["name"], s["state"]) for s in steps] == [
        ("j3-default sft", "done"), ("j3-default eval", "done"), ("j3-jepa-l1 sft", "failed"),
        ("j3-jepa-l1 eval", "skipped"), ("d3-sft decide", "done"), ("d3-qwen3-0.6b decide", "failed")]
    walls = {r["arm"] + " " + r["step"]: r["wall_s"] for r in map(json.loads, (work / "job/wall.jsonl").read_text().splitlines())}
    assert all(s["wall_s"] == walls[s["name"]] for s in steps if s["state"] in ("done", "failed"))
    assert walls["j3-default sft"] >= 1


def free_port() -> int:
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_watch_serves_the_console_from_status_json_without_credentials(cloud):
    import urllib.error
    import urllib.request
    run, calls, fake = cloud
    now = time.time()
    put(fake, "status.json", {"run_id": "pass1-test", "state": "running", "stage": "job: j3-default sft", "updated": now,
                              "beat_s": 60, "job": "tools/cloud/jobs/ab-758-759.bsh", "stages": [],
                              "steps": [{"name": "j3-default sft", "state": "running", "started": now - 30, "wall_s": 30},
                                        {"name": "j3-default eval", "state": "pending", "wall_s": None}],
                              "progress": {"stage": "sft", "step": 3, "total": 12, "time": "2099-01-01T00:00:00+00:00"},
                              "eta": {"likely": "2026-12-01T10:00:00Z", "latest": "2026-12-01T11:00:00Z", "basis": "job",
                                      "remaining_s": {"likely": 300, "latest": 450}},
                              "spend": {"spent_usd": 1.5, "stop_usd": 40, "elapsed_s": 900, "rate_usd_h": 1.891,
                                        "projected_usd": {"likely": 1.66, "latest": 1.74}}})
    port = free_port()
    proc = run("watch", "pass1-test", "--port", str(port), background=True, PASS1_BEAT_S="2",
               PASS1_VIEW_DIR=str(fake / "view"), AWS_SECRET_ACCESS_KEY="sentinel-secret-value", AWS_ACCESS_KEY_ID="sentinel-id")
    base = f"http://127.0.0.1:{port}"
    try:
        def fetched():
            try:
                with urllib.request.urlopen(base + "/api/state", timeout=2) as r:
                    body = r.read().decode()
                return body if not json.loads(body)["cloud"]["missing"] else None
            except (OSError, ValueError):
                return None
        body = wait_for(fetched, timeout=30, what="the bridge serving the fetched status")
        state = json.loads(body)
        assert state["cloud"]["stale"] is False and state["cloud"]["overall_percent"] == 75   # 900 / (900 + 300)
        assert [(r["name"], r["state"]) for r in state["status"]["stages"]] == [("j3-default sft", "running"), ("j3-default eval", "pending")]
        assert state["status"]["stages"][0]["progress"]["step"] == 3
        with urllib.request.urlopen(base + "/", timeout=2) as r:
            page = r.read().decode()
        assert "<title>Nanopipe</title>" in page
        with pytest.raises(urllib.error.HTTPError) as refused:   # read only: no control through the bridge
            urllib.request.urlopen(urllib.request.Request(base + "/api/control", data=b"{}", method="POST"), timeout=2)
        assert refused.value.code == 404
        assert "sentinel" not in body + page
        # The bridge process has no AWS variable; the watch process, which holds them, shows that ps lists environments.
        listing = subprocess.run(["ps", "axeww", "-o", "command="], capture_output=True, text=True).stdout.splitlines()
        watcher = [line for line in listing if "pass1.bsh watch pass1-test" in line]
        bridge = [line for line in listing if "ui.bsh cloud" in line]
        if any("sentinel-secret-value" in line for line in watcher):
            assert bridge and not [line for line in bridge if "sentinel" in line]
    finally:
        proc.terminate()
        proc.wait(timeout=10)
    assert not named(calls(), "s3", "sync") and all(c[:2] == ["s3", "cp"] for c in calls())   # reads status.json only
    wait_for(lambda: subprocess.run(["curl", "-fsS", "--max-time", "1", base + "/health"], capture_output=True).returncode != 0,
             timeout=10, what="the bridge to end with the watch")
