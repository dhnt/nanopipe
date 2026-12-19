"""Create a candidate without changing the current champion."""
from .. import core, ingest, lineage


def plan(state, available):
    if state["training"]:
        return state["training"]
    if state["versions"] and state["versions"][-1]["status"] == "candidate":
        raise core.UsageError("evaluate the pending candidate with nanopipe promote first")
    # Rejections and rollbacks remain in the journal. Never retry bad feedback
    # on a timer, and never put it into replay for another branch.
    attempted = {n for v in state["versions"] for n in v["generations"]}
    fresh = [n for n in available if n not in attempted]
    if fresh:
        return dict(id=len(state["versions"]), parent=state["champion"], generations=fresh)


def run_stage(profile, seed, device, input_path, values, metrics):
    from ..increment_train import train

    with lineage.writer(profile) as state:
        lineage.initialize(profile, state)
        job = plan(state, ingest.generations(profile))
        if not job:
            metrics["skipped"] = "no new generations"
            return
        parent = state["versions"][job["parent"]]
        def training_rows(numbers):
            return [r for n in numbers for r in ingest.rows(profile, n) if r["split"] == "train"]

        if not any(r["split"] == "heldout" for n in job["generations"] for r in ingest.rows(profile, n)):
            raise core.UsageError("ingest recent split=heldout feedback before training")
        fresh = training_rows(job["generations"])
        if not fresh:
            raise core.UsageError("no training rows in new generations")
        history = training_rows(parent["seen"])
        target = lineage.directory(profile, job["id"])
        target.mkdir(exist_ok=True)
        resume = target / "resume.pt"
        if not state["training"]:
            state["training"] = dict(job, seed=seed)
            lineage.write(profile, state)
        job = state["training"]
        result = train(profile, job["seed"], device, values, lineage.directory(profile, parent["id"]),
                       target, fresh, history, resume)
        (target / "DONE").write_text("ok\n")
        record = dict(job, status="candidate", seen=parent["seen"] + job["generations"], metrics=result)
        state["versions"].append(record)
        state["training"] = None
        lineage.write(profile, state)
        resume.unlink(missing_ok=True)
        metrics.update(record)
