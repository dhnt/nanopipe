"""Stage states, notes, ETA and the control verbs behind ``nanopipe status|eta|start|pause|resume|stop|logs``.

Agents and the page use the same paths. Everything is read from files under NANOPIPE_HOME:
``ui-state/<profile>/<NN>-<stage>.json`` (the Bash# runner's state record), the run directory's
``DONE`` and ``metrics.json``, and ``trace/<profile>/<NN>-<stage>/`` (P2's ``trace.jsonl`` and
``progress.json``, plus ``control``, ``pid`` and ``console.log`` written here). No torch import.
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from .core import BY_NAME, UsageError, home, trace_dir

STATES = ("pending", "running", "paused", "stopped", "done", "failed", "skipped", "refused")
EXIT = {"ok": 0, "usage": 2, "not_running": 3, "not_resumable": 4, "already_running": 5}
TAIL = 5
HISTORY = 5


class Refusal(Exception):
    def __init__(self, code: str, message: str, stage: str | None = None, state: str | None = None):
        super().__init__(message)
        self.code, self.stage, self.state = EXIT[code], stage, state


# ---------------------------------------------------------------- files

def _json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _events(name: str, profile: str) -> list[dict]:
    path = trace_dir(name, profile) / "trace.jsonl"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def _run_dir(name: str, profile: str) -> Path:
    return home() / "runs" / profile / f'{BY_NAME[name]["number"]}-{name}'


def _record(name: str, profile: str) -> dict | None:
    return _json(home() / "ui-state" / profile / f'{BY_NAME[name]["number"]}-{name}.json')


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _epoch(text) -> float | None:
    if not text:
        return None
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def alive(pid) -> bool:
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":  # os.kill(pid, 0) would terminate the process on Windows
        import ctypes
        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(handle)
        return code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def resumable(name: str) -> bool:
    return bool(BY_NAME[name].get("resumable"))


def algorithm(name: str) -> str | None:
    key = name.upper().replace("-", "_") + "_IMPL"
    notes = BY_NAME[name].get("notes") or {}
    return notes.get(os.environ.get(key) or "default") or notes.get("default")


# ---------------------------------------------------------------- state

def _live_pid(name: str, profile: str, since: float) -> tuple[int | None, bool | None]:
    """The process of the current run and whether it lives; (None, None) when none is known yet."""
    pid_file = trace_dir(name, profile) / "pid"
    try:
        if pid_file.stat().st_mtime >= since - 2:
            pid = int(pid_file.read_text().strip())
            return pid, alive(pid)
    except (OSError, ValueError):
        pass
    starts = [e for e in _events(name, profile) if e.get("event") == "start" and e.get("ts", 0) >= since - 2]
    if starts and starts[-1].get("pid"):
        return starts[-1]["pid"], alive(starts[-1]["pid"])
    return None, None


def state(name: str, profile: str, selected: bool = True) -> str:
    """Exactly one of STATES. The runner's record decides, checked against DONE and a live process."""
    if not selected:
        return "skipped"
    run_dir = _run_dir(name, profile)
    done = (run_dir / "DONE").is_file()
    record = _record(name, profile) if run_dir.is_dir() else None
    pid_file = trace_dir(name, profile) / "pid"
    started = (record or {}).get("started_epoch") or _epoch((record or {}).get("started")) or 0
    # A detached start writes its pid before the runner writes its record.
    try:
        if pid_file.stat().st_mtime > started + 2 and alive(pid_file.read_text().strip()):
            return "running"
    except OSError:
        pass
    current = (record or {}).get("state") or ("done" if done else "pending")
    if current == "done" and not done:
        current = "pending"
    if current == "running":
        pid, living = _live_pid(name, profile, started)
        if living is False:
            # The stage process ended. Its last trace event says how, until the runner records it; with
            # none, the run died without a word (a kill, a crash, a closed terminal).
            events = [e for e in _events(name, profile) if e.get("ts", 0) >= started - 2]
            last = _last(events, "start", "end", "paused", "stopped", "fail")
            ended = {"end": "done", "paused": "paused", "stopped": "stopped", "fail": "failed"}
            if last and last.get("event") in ended:
                current = ended[last["event"]]
            else:
                current = "stopped" if _control(name, profile) == "stop" else "failed"
    return current if current in STATES else "pending"


def _control(name: str, profile: str) -> str | None:
    try:
        return (trace_dir(name, profile) / "control").read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def progress(name: str, profile: str, since: float = 0) -> dict | None:
    record = _json(trace_dir(name, profile) / "progress.json")
    if not record:
        return None
    updated = _epoch(record.get("time"))
    if updated is not None and updated < since - 2:
        return None  # from an earlier run
    return {"step": record.get("step"), "total": record.get("total"), "loss": record.get("loss"),
            "rate": record.get("steps_per_s"), "eta_s": record.get("eta_s"),
            "updated": record.get("time"), **({"phase": record["phase"]} if record.get("phase") else {})}


def _last(events: list[dict], *kinds: str) -> dict | None:
    for event in reversed(events):
        if event.get("event") in kinds:
            return event
    return None


def note(name: str, profile: str, current: str, prog: dict | None, events: list[dict]) -> str:
    """One line on what the state means and what an agent can do next."""
    at = f" at step {prog['step']}/{prog['total']}" if prog and prog.get("step") is not None else ""
    can_resume = resumable(name)
    if current == "pending":
        return "Not run yet in this selection."
    if current == "running":
        how = ("pause saves a resume point" if can_resume
               else "not resumable: pause ends it as stopped and resume reruns it from the start")
        return f"Running{at}; {how}."
    if current == "paused":
        return f"Paused{at}; resume point saved; `nanopipe resume {name}` continues from it."
    if current == "stopped":
        if can_resume:
            return f"Stopped{at}; `nanopipe resume {name}` continues from the saved resume point."
        return f"Stopped{at}; not resumable: `nanopipe resume {name} --restart` reruns it from the start."
    if current == "done":
        return "Finished; the run directory holds DONE."
    if current in ("failed", "refused"):
        fail = _last(events, "fail")
        reason = f": {fail.get('error')}" if fail and fail.get("error") else ""
        return ("Refused before it started" if current == "refused" else "Failed") + reason
    return "Outside the current selection (PIPELINE or STAGES)."


def stage_view(name: str, profile: str, selected: bool = True) -> dict:
    record = _record(name, profile) or {}
    since = record.get("started_epoch") or _epoch(record.get("started")) or 0
    current = state(name, profile, selected)
    events = _events(name, profile)
    prog = progress(name, profile, since) if current in ("running", "paused", "stopped", "failed") else None
    return {"stage": name, "number": BY_NAME[name]["number"], "state": current,
            "note": note(name, profile, current, prog, events), "algorithm": algorithm(name),
            "resumable": resumable(name), "progress": prog, "trace_tail": events[-TAIL:]}


# ---------------------------------------------------------------- eta

def _cap(name: str, profile: str) -> float | None:
    value = BY_NAME[name].get("estimate_s")
    if isinstance(value, dict):
        value = value.get(profile)
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def history(name: str, profile: str) -> list[float]:
    """wall_s of earlier complete runs of this profile: trace ``end`` events, else metrics.json."""
    walls = [float(e["wall_s"]) for e in _events(name, profile)
             if e.get("event") == "end" and isinstance(e.get("wall_s"), (int, float))]
    if not walls:
        metrics = _json(_run_dir(name, profile) / "metrics.json")
        if metrics and isinstance(metrics.get("wall_s"), (int, float)):
            walls = [float(metrics["wall_s"])]
    return walls[-HISTORY:]


def estimate(name: str, profile: str, current: str, prog: dict | None, elapsed: float, now: float) -> dict:
    """Remaining seconds, likely and latest, with the basis: measured, then history, then cap."""
    if current == "done":
        return {"stage": name, "likely_s": 0, "latest_s": 0, "basis": "done"}
    cap, walls = _cap(name, profile), history(name, profile)
    running = current == "running"
    upper = None
    if cap is not None:
        upper = max(0.0, cap - (elapsed if running else 0))
    elif walls:
        upper = max(0.0, max(walls) - (elapsed if running else 0))
    measured = prog and isinstance(prog.get("eta_s"), (int, float)) and (running or resumable(name))
    if measured:
        likely = float(prog["eta_s"])
        updated = _epoch(prog.get("updated"))
        if running and updated:
            likely = max(0.0, likely - (now - updated))
        basis = "measured"
    elif walls:
        ordered = sorted(walls)
        likely, basis = max(0.0, ordered[len(ordered) // 2] - (elapsed if running else 0)), "history"
    elif cap is not None:
        likely, basis = upper, "cap"
    else:
        return {"stage": name, "likely_s": None, "latest_s": None, "basis": "unknown"}
    latest = max(likely, upper) if upper is not None else likely
    return {"stage": name, "likely_s": round(likely, 1), "latest_s": round(latest, 1), "basis": basis}


def eta(profile: str, selected: list[str], now: float | None = None) -> dict:
    now = time.time() if now is None else now
    stages = []
    for name in selected:
        record = _record(name, profile) or {}
        since = record.get("started_epoch") or _epoch(record.get("started")) or 0
        current = state(name, profile)
        prog = progress(name, profile, since) if current in ("running", "paused", "stopped") else None
        elapsed = now - since if current == "running" and since else 0.0
        stages.append(estimate(name, profile, current, prog, elapsed, now))
    unknown = [s["stage"] for s in stages if s["basis"] == "unknown"]
    likely = None if unknown else sum(s["likely_s"] for s in stages)
    latest = None if unknown else sum(s["latest_s"] for s in stages)
    return {"now": _iso(now),
            "likely": None if likely is None else _iso(now + likely),
            "latest": None if latest is None else _iso(now + latest),
            "remaining_s": {"likely": likely if likely is None else round(likely, 1),
                            "latest": latest if latest is None else round(latest, 1)},
            "unknown": unknown, "stages": stages}


def _duration(seconds) -> str:
    if seconds is None:
        return "unknown"
    seconds = int(seconds)
    return f"{seconds // 3600}h{seconds % 3600 // 60:02d}m" if seconds >= 3600 else f"{seconds // 60}m{seconds % 60:02d}s"


def eta_text(report: dict) -> str:
    if report["likely"] is None:
        head = f"finish unknown: no estimate for {', '.join(report['unknown'])} (no progress, history or cap)"
    else:
        head = (f"likely {report['likely']} (in {_duration(report['remaining_s']['likely'])}), "
                f"at latest {report['latest']} (in {_duration(report['remaining_s']['latest'])})")
    rows = [f"  {s['stage']}: {s['basis']}" + ("" if s["basis"] in ("done", "unknown") else
            f" likely {_duration(s['likely_s'])}, latest {_duration(s['latest_s'])}") for s in report["stages"]]
    return "\n".join([head, *rows])


# ---------------------------------------------------------------- status

def status(profile: str, rows: list[dict] | None, selected: list[str], only: str | None = None) -> dict:
    """The open status form: the runner's rows (``status --json --all``) with state, note, progress and
    trace tail, plus the chain ETA. ``only`` narrows it to one stage."""
    if rows is None:
        rows = [{"name": name, "number": BY_NAME[name]["number"]} for name in selected]
    out = []
    for row in rows:
        if only and row["name"] != only:
            continue
        view = stage_view(row["name"], profile, row.get("selected", True))
        out.append({**row, **view})
    if only and not out:
        raise Refusal("usage", f"unknown stage: {only}")
    return {"profile": profile, "home": str(home()), "stages": out, "eta": eta(profile, selected)}


def status_text(report: dict) -> str:
    lines = []
    for row in report["stages"]:
        prog, extra = row.get("progress"), ""
        if prog and prog.get("step") is not None:
            extra = f" {prog['step']}/{prog['total']}" + (f" loss={prog['loss']:.4f}" if isinstance(prog.get("loss"), (int, float)) else "")
        lines.append(f"{row['number']} {row['stage']}: {row['state']}{extra}")
        lines.append(f"   {row['note']}")
        if row.get("algorithm"):
            lines.append(f"   algorithm: {row['algorithm']}")
    lines.append("eta: " + eta_text(report["eta"]).replace("\n", "\n     "))
    return "\n".join(lines)


# ---------------------------------------------------------------- control verbs

def _need_stage(name: str | None) -> str:
    if not name:
        raise Refusal("usage", "a stage is required")
    if name not in BY_NAME:
        raise Refusal("usage", f"unknown stage: {name}")
    return name


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f".tmp.{os.getpid()}")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, path)


def _spawn(root: Path, args: list[str], log: Path, pid_file: Path) -> int:
    """Run ``nanopipe ARGS`` detached (own session), output appended to ``log``, pid recorded."""
    bashy = shutil.which("bashy")
    if not bashy:
        raise Refusal("usage", "bashy is not on PATH")
    log.parent.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "NANOPIPE_DETACHED": "1"}
    with open(log, "ab") as handle:
        kwargs = {"start_new_session": True} if os.name != "nt" else {
            "creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS}
        proc = subprocess.Popen([bashy, "--bashsharp", str(root / "nanopipe"), *args], cwd=str(root), env=env,
                                stdin=subprocess.DEVNULL, stdout=handle, stderr=handle, **kwargs)
    _write(pid_file, f"{proc.pid}\n")
    return proc.pid


def _chain_pid(profile: str) -> Path:
    return home() / "trace" / profile / "chain.pid"


def _chain_running(profile: str) -> bool:
    try:
        return alive(_chain_pid(profile).read_text().strip())
    except OSError:
        return False


def start(root: Path, profile: str, name: str | None, chain: bool, selected: list[str], seed: str = "",
          chain_from: str = "") -> dict:
    if chain:
        if _chain_running(profile):
            raise Refusal("already_running", "the chain is already running", state="running")
        for stage in selected:
            (trace_dir(stage, profile) / "control").unlink(missing_ok=True)
        args = ["chain", "--profile", profile]
        env_from = os.environ.pop("NANOPIPE_CHAIN_FROM", None)
        if chain_from:
            os.environ["NANOPIPE_CHAIN_FROM"] = chain_from
        try:
            pid = _spawn(root, args, home() / "trace" / profile / "chain.log", _chain_pid(profile))
        finally:
            os.environ.pop("NANOPIPE_CHAIN_FROM", None)
            if env_from is not None:
                os.environ["NANOPIPE_CHAIN_FROM"] = env_from
        where = f" from {chain_from}" if chain_from else ""
        return {"ok": True, "stage": None, "state": "running", "pid": pid,
                "message": f"chain started{where} (pid {pid}); log: {home() / 'trace' / profile / 'chain.log'}"}
    name = _need_stage(name)
    if name not in selected:
        raise Refusal("usage", f"{name} is not in the current selection")
    if state(name, profile) == "running":
        raise Refusal("already_running", f"{name} is already running", name, "running")
    directory = trace_dir(name, profile)
    (directory / "control").unlink(missing_ok=True)
    args = ["run", name, "--profile", profile] + (["--seed", seed] if seed else [])
    pid = _spawn(root, args, directory / "console.log", directory / "pid")
    return {"ok": True, "stage": name, "state": "running", "pid": pid,
            "message": f"{name} started (pid {pid}); `nanopipe logs {name} --follow` shows its output"}


def pause(profile: str, name: str | None, action: str = "pause", now: bool = False) -> dict:
    name = _need_stage(name)
    current = state(name, profile)
    if current != "running":
        raise Refusal("not_running", f"{name} is not running (state {current})", name, current)
    _write(trace_dir(name, profile) / "control", action + "\n")
    if action == "stop" and now:
        starts = [e for e in _events(name, profile) if e.get("event") == "start"]
        target = starts[-1].get("pid") if starts and alive(starts[-1].get("pid")) else None
        if target is None:
            return {"ok": True, "stage": name, "state": "running",
                    "message": f"{name}: stop requested; no stage process to signal yet, it stops at its next check"}
        os.kill(int(target), signal.SIGTERM)
        return {"ok": True, "stage": name, "state": "running",
                "message": f"{name}: SIGTERM sent to pid {target}; it stops now without a resume point"}
    if action == "pause":
        how = ("it saves its resume point and exits as paused" if resumable(name)
               else "not resumable: it exits as stopped, and resume reruns it from the start")
    else:
        how = "it exits as stopped at its next check" + (", keeping its resume point" if resumable(name) else "")
    return {"ok": True, "stage": name, "state": "running", "message": f"{name}: {action} requested; {how}"}


def resume(root: Path, profile: str, name: str | None, chain: bool, selected: list[str], restart: bool) -> dict:
    if chain:
        if _chain_running(profile):
            raise Refusal("already_running", "the chain is already running", state="running")
        first = next((s for s in selected if state(s, profile) != "done"), None)
        if first is None:
            return {"ok": True, "stage": None, "state": "done", "message": "every selected stage is done"}
        current = state(first, profile)
        if current == "running":
            raise Refusal("already_running", f"{first} is already running", first, current)
        if current in ("paused", "stopped") and not resumable(first) and not restart:
            raise Refusal("not_resumable", f"{first} is not resumable; add --restart to rerun it from the start",
                          first, current)
        result = start(root, profile, None, True, selected, chain_from=first)
        result["stage"] = first
        return result
    name = _need_stage(name)
    current = state(name, profile)
    if current == "running":
        raise Refusal("already_running", f"{name} is already running", name, current)
    if current not in ("paused", "stopped", "failed"):
        raise Refusal("usage", f"{name} has nothing to resume (state {current}); use start", name, current)
    if not resumable(name) and not restart:
        raise Refusal("not_resumable", f"{name} is not resumable; `nanopipe resume {name} --restart` reruns it "
                      "from the start", name, current)
    # The resume point is tied to the run's seed: reuse the one the interrupted run started with.
    begun = _last(_events(name, profile), "start")
    seed = str(begun["seed"]) if begun and begun.get("seed") is not None and resumable(name) else ""
    result = start(root, profile, name, False, selected, seed)
    how = "continues from its resume point" if resumable(name) else "reruns from the start (not resumable)"
    result["message"] = f"{name} {how} (pid {result['pid']})"
    return result


def logs(profile: str, name: str | None, trace: bool, follow: bool, out=None) -> int:
    out = out or sys.stdout
    name = _need_stage(name)
    directory = trace_dir(name, profile)
    console, final = directory / "console.log", _run_dir(name, profile) / "log.txt"
    path = directory / "trace.jsonl" if trace else (console if console.is_file() else final)
    if not path.is_file() and not follow:
        raise Refusal("usage", f"{name}: no {'trace' if trace else 'log'} yet")
    position = 0
    while True:
        ended = not follow or state(name, profile) != "running"  # checked first: the read below gets the last lines
        if path.is_file():
            with open(path, "rb") as handle:
                handle.seek(position)
                chunk = handle.read()
                position += len(chunk)
            out.write(chunk.decode("utf-8", "replace"))
            out.flush()
        if ended:
            return 0
        time.sleep(float(os.environ.get("NANOPIPE_FOLLOW_S") or 1))


def _dump(value) -> str:
    return json.dumps(value, separators=(",", ":"))


# ---------------------------------------------------------------- CLI entry (called from the launcher fence)

def main(command: str, profile: str, root: str, arg: str, options: dict) -> int:
    as_json = bool(options.get("json"))
    selected = [s for s in (options.get("selected") or "").split(",") if s]
    name = arg or None
    try:
        if command == "status":
            rows = json.loads(options["rows"]) if options.get("rows") else None
            report = status(profile, rows, selected, only=name)
            print(_dump(report) if as_json else status_text(report))
            return 0
        if command == "eta":
            report = eta(profile, selected)
            print(_dump(report) if as_json else eta_text(report))
            return 0
        if command == "logs":
            return logs(profile, name, bool(options.get("trace")), bool(options.get("follow")))
        if command == "start":
            result = start(Path(root), profile, name, bool(options.get("chain")), selected, options.get("seed") or "")
        elif command == "pause":
            result = pause(profile, name, "pause")
        elif command == "stop":
            result = pause(profile, name, "stop", now=bool(options.get("now")))
        elif command == "resume":
            result = resume(Path(root), profile, name, bool(options.get("chain")), selected,
                            bool(options.get("restart")))
        else:
            raise Refusal("usage", f"unknown command: {command}")
    except Refusal as exc:
        if as_json:
            print(_dump({"ok": False, "stage": exc.stage or name, "state": exc.state, "message": str(exc)}))
        print(f"nanopipe: {exc}", file=sys.stderr)
        return exc.code
    except UsageError as exc:
        if as_json:
            print(_dump({"ok": False, "stage": name, "state": None, "message": str(exc)}))
        print(f"nanopipe: {exc}", file=sys.stderr)
        return 2
    print(_dump(result) if as_json else result["message"])
    return 0
