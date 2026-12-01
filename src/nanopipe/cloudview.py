"""The console's view of a cloud run (S758 P10): the page's ``api/state`` payload from a run's ``status.json``.

No AWS here. ``tools/cloud/pass1.bsh watch RUN_ID`` fetches ``runs/RUN_ID/status.json`` with the operator's own
credentials into a local view folder; the page's bridge (``stages/ui.bsh cloud``) reads that file and calls
:func:`state`. The payload has the shape of the local console's (``stages``, ``status``, ``eta``) plus ``cloud``,
so the same page draws it. A status older than two heartbeats, or none, is stale: then nothing is shown as
current (no progress, no ETA, no active ring).
"""
from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path

ENDED = ("done", "failed", "stopped")
STALE_BEATS = 2
STEP_STATES = ("pending", "running", "paused", "done", "failed", "skipped")


def registry(path: Path) -> dict:
    """Stage name -> its row in stages/stages.yaml (full name, description, explanation)."""
    try:
        return {s["name"]: s for s in json.loads(Path(path).read_text())["stages"]}
    except (OSError, ValueError, KeyError):
        return {}


def _epoch(text) -> float | None:
    if isinstance(text, (int, float)):
        return float(text)
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _chain_steps(status: dict) -> list[dict]:
    """The chain's stages: the planned list (status.plan) with the recorded results and the current stage."""
    rows = {r.get("name"): r for r in status.get("stages") or [] if r.get("kind") == "stage"}
    plan = status.get("plan") or list(rows)
    current, state = str(status.get("stage") or ""), status.get("state")
    out = []
    for name in plan:
        row = rows.get(name)
        if row is not None:
            result = str(row.get("result") or "")
            step_state = "done" if row.get("rc") == 0 else "stopped" if result.startswith("stopped") else "failed"
            out.append({"name": name, "state": step_state, "wall_s": row.get("wall_s"), "result": result})
        elif name == current and state in ("running", "paused"):
            out.append({"name": name, "state": state, "wall_s": None, "result": None})
        else:
            out.append({"name": name, "state": "pending", "wall_s": None, "result": None})
    return out


def _job_steps(status: dict, now: float) -> list[dict]:
    out = []
    for row in status.get("steps") or []:
        if not isinstance(row, dict) or not row.get("name"):
            continue
        step_state = row.get("state") if row.get("state") in STEP_STATES else "pending"
        wall = row.get("wall_s")
        if step_state == "running" and isinstance(row.get("started"), (int, float)):
            wall = max(now - row["started"], 0)
        out.append({"name": str(row["name"]), "state": step_state, "wall_s": wall, "started": row.get("started"),
                    "result": row.get("result")})
    return out


def _stage_of(name: str, known: dict) -> str | None:
    """The pipeline stage a step runs: the step name itself, or its last word ("j3-default sft" -> sft)."""
    for candidate in (name, name.split()[-1] if name.split() else name):
        if candidate in known:
            return candidate
    return None


def _progress_for(step: dict, progress: dict | None, stage: str | None, job: bool) -> dict | None:
    """The live progress report, only when it belongs to this running step (same stage, newer than its start)."""
    if not progress or step["state"] not in ("running", "paused") or not isinstance(progress.get("step"), (int, float)):
        return None
    if progress.get("stage") not in (step["name"], stage):
        return None
    reported, started = _epoch(progress.get("time")), step.get("started")
    if job and isinstance(started, (int, float)) and reported is not None and reported < started:
        return None   # an earlier step's last report (S758 P9): not this step's progress
    return {"step": progress["step"], "total": progress.get("total"), "loss": progress.get("loss"),
            "rate": progress.get("steps_per_s"), "eta_s": progress.get("eta_s"), "updated": progress.get("time")}


def state(status: dict | None, now: float, beat_s: int, run_id: str, known: dict | None = None) -> dict:
    """The page payload for a cloud run; ``status`` is the fetched status.json or None when there is none yet."""
    known = known or {}
    missing = not isinstance(status, dict)
    status = {} if missing else status
    beat = int(status.get("beat_s") or beat_s or 60)
    updated = status.get("updated")
    age = max(now - updated, 0) if isinstance(updated, (int, float)) else None
    run_state = status.get("state")
    ended = run_state in ENDED
    stale = missing or age is None or (not ended and age > STALE_BEATS * beat)
    job = bool(status.get("job"))
    steps = _job_steps(status, now) if job else _chain_steps(status)
    progress = status.get("progress") if isinstance(status.get("progress"), dict) else None

    stage_rows, status_rows = [], []
    for index, step in enumerate(steps, 1):
        stage = _stage_of(step["name"], known)
        info = known.get(stage, {}) if stage else {}
        shown = step["state"]
        if stale and shown in ("running", "paused"):
            shown = "unknown"   # last seen running; not shown as current
        live = None if stale else _progress_for(step, progress, stage, job)
        number = str(index) if job else str(info.get("number") or index)
        stage_rows.append({"number": number, "name": step["name"], "full_name": info.get("full_name"),
                           "description": (f"Job step {index} of {len(steps)}" + (f": {info['description']}" if info.get("description") else ".")) if job
                           else info.get("description") or "Pipeline stage.",
                           "explain": info.get("explain"), "stage": stage, "selected": True, "kind": info.get("kind")})
        note = {"unknown": f"No fresh status: last seen {step['state']} {math.floor(age) if age is not None else '?'} s ago.",
                "pending": "Not started yet.", "running": "Running on the cloud instance.",
                "paused": "Paused on the cloud instance.", "done": "Finished.", "failed": "Failed.",
                "skipped": "Will not run (an earlier step it needs did not pass).",
                "stopped": "Stopped."}.get(shown, "")
        status_rows.append({"name": step["name"], "number": number, "state": shown, "selected": True,
                            "wall_s": step["wall_s"], "progress": live, "note": note, "result": step.get("result"),
                            "started": None, "finished": None, "device": None, "input": None, "run_dir": None,
                            "metrics": None})

    eta_in = status.get("eta") if isinstance(status.get("eta"), dict) else {}
    spend = status.get("spend") if isinstance(status.get("spend"), dict) else None
    eta = None
    overall = None
    if not stale and not ended and eta_in:
        left = (eta_in.get("remaining_s") or {}).get("likely")
        eta = {"likely": eta_in.get("likely"), "latest": eta_in.get("latest"), "remaining_s": eta_in.get("remaining_s"),
               "unknown": [], "basis": eta_in.get("basis"), "deadline": eta_in.get("deadline"),
               "beyond_deadline": bool(eta_in.get("beyond_deadline")),
               "stages": [] if job else [s for s in eta_in.get("stages") or [] if isinstance(s, dict)]}
        elapsed = (spend or {}).get("elapsed_s")
        if isinstance(left, (int, float)) and isinstance(elapsed, (int, float)) and elapsed + left > 0:
            overall = min(100, math.floor(100 * elapsed / (elapsed + left)))
    active = next((s for s in status_rows if s["state"] == "running"), None) or next(
        (s for s in status_rows if s["state"] == "paused"), None)
    cloud = {"run_id": status.get("run_id") or run_id, "state": run_state, "stage": status.get("stage"),
             "reason": status.get("reason") or None, "updated": updated, "age_s": None if age is None else math.floor(age),
             "beat_s": beat, "stale_after_s": STALE_BEATS * beat, "stale": stale, "missing": missing, "ended": ended,
             "finished": updated if ended else None, "mode": "job" if job else "chain", "job": status.get("job"),
             "restored_from": status.get("restored_from"), "spend": spend, "basis": (eta or {}).get("basis"), "overall_percent": overall,
             "active": active["name"] if active else None}
    return {"cloud": cloud,
            "stages": {"stages": stage_rows, "selection": {"mode": "cloud", "value": cloud["run_id"]}},
            "status": {"profile": "cloud", "home": None, "stages": status_rows},
            "eta": eta}
