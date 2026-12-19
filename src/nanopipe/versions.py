"""Evaluate a pending candidate and atomically switch the training champion."""
import json
import shutil
import sys
from contextlib import redirect_stdout
from datetime import datetime, timezone

from . import core, ingest, lineage


def _ready(profile, version):
    path = lineage.directory(profile, version)
    if not (path / "DONE").is_file() or not any((path / "ckpt").glob("model_*.pt")):
        raise core.UsageError(f"incomplete checkpoint v{version}")
    return path


def _publish(profile, state, event, keep):
    event.update(champion=state["champion"], time=datetime.now(timezone.utc).isoformat())
    state["events"].append(event)
    # Keep the active version and its immediate predecessor even after a
    # rollback. Rejected weights are disposable. All gate reports survive.
    retain = [state["champion"]]
    for change in reversed(state["events"]):
        previous = change["previous"]
        if previous not in retain and not state["versions"][previous].get("pruned"):
            retain.append(previous)
    for row in state["versions"]:
        if row["id"] not in retain[:keep]:
            row["pruned"] = True
    lineage.write(profile, state)
    for row in state["versions"]:
        if row.get("pruned"):
            path = lineage.directory(profile, row["id"])
            if path.exists():
                shutil.rmtree(path)
    return event


def change(profile, action, target=None):
    values = core.profile_values(profile)
    keep = int(values.get("INCR_KEEP", 3))
    if keep < 2:
        raise core.UsageError("INCR_KEEP must be at least 2 for rollback")
    with lineage.writer(profile) as state:
        current = state["champion"]
        if current is None or state["training"]:
            raise core.UsageError("need a completed increment")
        lineage.require_tokenizer(profile, state)
        versions = state["versions"]
        candidate = versions[-1]
        event = dict(previous=current, action=action)
        if action == "rollback":
            if candidate["status"] == "candidate":
                raise core.UsageError("evaluate the pending candidate before rollback")
            if target is None:
                target = versions[current]["parent"]
            if (target is None or target == current or not 0 <= target < len(versions)
                    or versions[target]["status"] not in ("base", "promoted") or versions[target].get("pruned")):
                raise core.UsageError("rollback needs another retained, approved version")
            _ready(profile, target)
            state["champion"] = target
        elif action == "promote":
            if candidate["status"] != "candidate" or candidate["parent"] != current:
                raise core.UsageError("no pending candidate for the current champion")
            from .promotion_gate import evaluate
            recent = [r for n in candidate["generations"] for r in ingest.rows(profile, n)
                      if r["split"] == "heldout"]
            if not recent:
                raise core.UsageError("missing recent held-out slice")
            with redirect_stdout(sys.stderr):
                gate = evaluate(profile, values, _ready(profile, current),
                                _ready(profile, candidate["id"]), recent)
            passed = gate["passed"] is True
            candidate.update(gate=gate, status="promoted" if passed else "rejected")
            if passed:
                state["champion"] = candidate["id"]
            event.update(candidate=candidate["id"], gate=gate, result=candidate["status"])
        else:
            raise core.UsageError("unknown version action")
        return _publish(profile, state, event, keep)


def report(profile):
    state = lineage.read(profile)
    if state["champion"] is not None:
        state["path"] = str(lineage.directory(profile, state["champion"]))
    return state


def main(action, profile, arg, as_json):
    if action == "versions":
        result = report(profile)
    else:
        target = int(arg.removeprefix("v")) if arg else None
        result = change(profile, action, target)
    if as_json:
        print(json.dumps(result, allow_nan=False))
    else:
        current = result["champion"]
        print("No champion yet" if current is None else f"Champion v{current}")
        if "result" in result:
            print(f"Candidate v{result['candidate']} {result['result']}")
        for row in result.get("versions", []):
            print(f"v{row['id']} {row['status']} generations {row['generations']}"
                  + (" (pruned)" if row.get("pruned") else ""))
    return 3 if result.get("result") == "rejected" else 0
