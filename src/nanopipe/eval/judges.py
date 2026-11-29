"""Judges for the domain task sets. Everything runs locally; no judge touches the network.

Each judge takes a task row and the model's completion text and returns a dict
{"ok": bool, ...}. `extract_code` pulls the first fenced block out of a completion.
"""
from __future__ import annotations

import json
import os
import re
import shutil
from types import SimpleNamespace
from nanopipe.adapters import run as adapter_run
import tempfile
from pathlib import Path

FENCE = re.compile(r"```[a-zA-Z#]*\n(.*?)```", re.DOTALL)
TIMEOUT_S = 10


def extract_code(completion: str) -> str:
    match = FENCE.search(completion)
    return (match.group(1) if match else completion).strip() + "\n"


def _clean_env(home: str | None = None) -> dict[str, str]:
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LC_ALL": "C", "BASHY_HINTS": "off"}
    if home:
        env["HOME"] = home
    return env


def _run(argv: list[str], cwd: str, env: dict[str, str], timeout: float = TIMEOUT_S):
    result = adapter_run(argv, cwd=cwd, env=env, timeout=timeout, text=True)
    return None if result["timed_out"] else SimpleNamespace(returncode=result["exit_code"],
                                                           stdout=result["stdout"], stderr=result["stderr"])


def bashy_available() -> bool:
    return shutil.which("bashy") is not None


def judge_bash(task: dict, completion: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="np-bash-") as tmp:
        for name, content in task.get("setup", {}).items():
            path = Path(tmp, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        script = Path(tempfile.mkdtemp(prefix="np-script-"), "task.sh")
        try:
            script.write_text(extract_code(completion), encoding="utf-8")
            proc = _run(["bash", str(script)], tmp, _clean_env(tmp))
            if proc is None or proc.returncode != 0:
                return {"ok": False, "reason": "timeout" if proc is None else f"exit {proc.returncode}"}
            expect = task["expect"]
            if "stdout" in expect:
                return {"ok": proc.stdout.strip() == expect["stdout"].strip(), "reason": "stdout"}
            for name, content in expect["files"].items():
                path = Path(tmp, name)
                if not path.is_file() or path.read_text(encoding="utf-8").strip() != content.strip():
                    return {"ok": False, "reason": f"file {name}"}
            return {"ok": True, "reason": "files"}
        finally:
            shutil.rmtree(script.parent, ignore_errors=True)


def judge_bashsharp(task: dict, completion: str) -> dict:
    """Judged twice: `bashy --bashsharp --check`, then by running the program."""
    with tempfile.TemporaryDirectory(prefix="np-bsh-") as tmp:
        program = Path(tmp, "task.bsh")
        program.write_text(extract_code(completion), encoding="utf-8")
        env = {**os.environ, "BASHY_HINTS": "off", "LC_ALL": "C"}
        check = _run(["bashy", "--bashsharp", "--check", str(program)], tmp, env)
        if check is None or check.returncode != 0:
            return {"ok": False, "check": False, "reason": "check"}
        proc = _run(["bashy", "--bashsharp", str(program)], tmp, env)
        if proc is None or proc.returncode != 0:
            return {"ok": False, "check": True, "reason": "run"}
        return {"ok": proc.stdout.strip() == task["expect"]["stdout"].strip(), "check": True, "reason": "stdout"}


class StoreRunner:
    """Runs todo/sprint scripts in a throwaway HOME and reads the resulting store state.

    The HOME is reused across tasks; its todo and sprint stores are wiped between tasks.
    """

    def __init__(self):
        import atexit
        self.home = tempfile.mkdtemp(prefix="np-home-")
        atexit.register(self.close)  # also when the caller never reaches close()

    def close(self):
        # The todo/sprint preflight can leave read-only files (a Go module cache) in this HOME;
        # make them writable before removing, or rmtree silently leaves the folder (KI-2).
        if not self.home or not os.path.isdir(self.home):
            return

        def _writable(func, path, _exc_info):
            try:
                os.chmod(path, 0o700)
                func(path)
            except OSError:
                pass

        for root, dirs, _files in os.walk(self.home):
            for d in dirs:
                try:
                    os.chmod(os.path.join(root, d), 0o700)
                except OSError:
                    pass
        shutil.rmtree(self.home, onerror=_writable)

    def _wipe(self):
        for sub in ("todo", "sprint"):
            shutil.rmtree(Path(self.home, ".bashy", sub), ignore_errors=True)

    def state(self) -> dict:
        todos = []
        for md in sorted(Path(self.home, ".bashy", "todo").glob("*/*.md")):
            front = {}
            lines = md.read_text(encoding="utf-8").splitlines()
            if lines and lines[0] == "---":
                for line in lines[1:]:
                    if line == "---":
                        break
                    key, _, value = line.partition(":")
                    front[key.strip()] = value.strip()
            todos.append({"title": front.get("title", ""), "status": front.get("status", "")})
        sprints = []
        queue = Path(self.home, ".bashy", "sprint", "queue.json")
        if queue.is_file():
            sprints = [{"title": s["title"]} for s in json.loads(queue.read_text(encoding="utf-8")).get("stories") or []]
        return {"todos": sorted(todos, key=lambda t: (t["title"], t["status"])),
                "sprints": sorted(sprints, key=lambda s: s["title"])}

    def preflight(self) -> str | None:
        """None when bashy todo/sprint work offline in a throwaway HOME, else the reason."""
        if not bashy_available():
            return "bashy not on PATH"
        self._wipe()
        proc = _run(["bash", "-c", "bashy todo --user add preflight && bashy sprint add Preflight"], self.home,
                    _clean_env(self.home), timeout=20)
        ok = proc is not None and proc.returncode == 0 and self.state()["todos"] and self.state()["sprints"]
        self._wipe()
        return None if ok else "bashy todo/sprint do not run in a throwaway HOME offline"

    def judge(self, task: dict, completion: str) -> dict:
        self._wipe()
        script = Path(tempfile.mkdtemp(prefix="np-script-"), "task.sh")
        try:
            script.write_text(extract_code(completion), encoding="utf-8")
            # The repo's HOME is never visible to the script: only the throwaway one is.
            proc = _run(["bash", str(script)], self.home, _clean_env(self.home), timeout=60)
            want = {"todos": sorted(task["expect"]["todos"], key=lambda t: (t["title"], t["status"])),
                    "sprints": sorted(task["expect"]["sprints"], key=lambda s: s["title"])}
            return {"ok": proc is not None and self.state() == want, "reason": "store state"}
        finally:
            shutil.rmtree(script.parent, ignore_errors=True)
            self._wipe()


JUDGES = {"bash": judge_bash, "bashsharp": judge_bashsharp}
