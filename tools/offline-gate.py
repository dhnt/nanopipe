"""Run only inside a fresh, network-disabled Linux gate container."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def run(*args, expected=0, **settings):
    print("+", *args, flush=True)
    result = subprocess.run(args, env={**os.environ, **settings}, stdout=subprocess.PIPE, text=True)
    print(result.stdout, flush=True)
    check(result.returncode == expected, f"{args} returned {result.returncode}, expected {expected}")
    return result.stdout


def cli(*args, **options):
    return json.loads(run("./nanopipe", *args, "--profile", "tiny", "--json", **options))


def main(kit):
    start = time.monotonic()
    interfaces = sorted(p.name for p in Path("/sys/class/net").iterdir())
    check(interfaces == ["lo"], f"expected loopback only, got {interfaces}")
    home = Path(os.environ["NANOPIPE_HOME"])
    check(home.is_absolute() and not home.exists() and not Path(".venv").exists(), "need a clean installation")
    os.environ.update(NANOPIPE_OFFLINE="1", OMP_NUM_THREADS="1", BASHY_HINTS="off", PYTHONPATH="src")
    run(sys.executable, "-m", "nanopipe.bundle", "install", kit, "--defer-image")
    # Bash# chooses its Python interpreter before evaluating the launcher.
    os.environ.update(BASHPP_PYTHON=str(Path.cwd() / ".venv/bin/python"),
                      PATH=str(Path.cwd() / ".venv/bin") + os.pathsep + os.environ["PATH"])
    run("./nanopipe", "chain", "--profile", "tiny", PIPELINE="chat")
    os.environ.update(INCR_BASE=str(home / "runs/tiny/06-sft"))
    inbox = home / "inbox"
    inbox.mkdir()
    for i, (question, answer, probe, expected) in enumerate([
        ("Show the date", "date", "Show hours and minutes", "date +%R"),
        ("Count lines", "wc -l", "List directories", "ls -d */"),
        ("Display a file", "cat file", "Show the first line", "head -1 file"),
    ], 1):
        row = dict(prompt=question, answer=answer, licence="MIT", label_source="synthetic")
        if i == 3:
            row.update(chosen=answer, rejected="false")
        held = dict(prompt=probe, answer=expected, licence="MIT", split="heldout", label_source="synthetic")
        (inbox / f"{i}.jsonl").write_text(json.dumps(row) + "\n" + json.dumps(held) + "\n")
        # Deliberately overshoot the second update. Same measured gate and limits every time.
        os.environ["INCR_LEARNING_RATE"] = "1" if i == 2 else "0.00001"
        if i == 1:
            tick = cli("tick", str(inbox))
            check(tick["increment"]["state"] == "running", "scheduler did not launch")
            deadline = time.monotonic() + 90
            while True:
                status = cli("status", "increment")["stages"][0]["state"]
                if status == "done":
                    break
                check(status in ("pending", "running") and time.monotonic() < deadline, "scheduled run failed")
                time.sleep(1)
        else:
            check(cli("ingest", str(inbox))["generation"] == i, "inbox generation mismatch")
            run("./nanopipe", "run", "increment", "--profile", "tiny")
        decision = cli("promote", expected=3 if i == 2 else 0)
        check(decision["champion"] == (1 if i == 2 else i), "unexpected champion")
        check(decision["gate"]["passed"] == (i != 2), "unexpected gate decision")
    versions = cli("versions")["versions"]
    check(versions[3]["seen"] == [1, 3] and versions[3]["metrics"]["dpo_steps"] == 1, "lineage or DPO")
    check(all(v["metrics"]["replay_rows"] for v in versions[1:]), "missing replay")
    check(cli("rollback")["champion"] == 1, "rollback failed")
    final = cli("versions")
    check(Path(final["path"]).samefile(home / "versions/tiny/v1"), "wrong rollback checkpoint")
    digest = hashlib.sha256((Path(final["path"]) / "ckpt/model_000000.pt").read_bytes()).hexdigest()
    print(json.dumps(dict(offline=True, interfaces=interfaces, seconds=round(time.monotonic() - start, 2),
                          champion=final["champion"], sha256=digest, decisions=[v["status"] for v in versions])))


if __name__ == "__main__":
    main(sys.argv[1])
