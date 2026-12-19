"""A cron tick starts at most one increment. The operator owns promotion."""
from pathlib import Path

from filelock import FileLock, Timeout

from . import control, core, ingest, lineage
from .stages.increment import plan


def tick(profile, inbox):
    core.profile_values(profile)
    path = lineage.root(profile)
    path.mkdir(parents=True, exist_ok=True)
    try:
        with FileLock(path / ".tick.lock", timeout=0):
            state = lineage.read(profile)
            status = control.state("increment", profile)
            if state["training"] or status in ("running", "paused", "stopped", "failed"):
                return dict(skipped=f"increment {status}")
            if state["versions"] and state["versions"][-1]["status"] == "candidate":
                return dict(skipped="pending promotion")
            report = ingest.ingest(profile, Path(inbox))
            job = plan(state, ingest.generations(profile))
            if not job:
                return dict(skipped="no new generations", ingest=report)
            splits = {row["split"] for n in job["generations"] for row in ingest.rows(profile, n)}
            if splits != {"train", "heldout"}:
                return dict(skipped="waiting for training and held-out rows", ingest=report)
            started = control.start(core.ROOT, profile, "increment", False, ["increment"])
            return dict(ingest=report, increment=started)
    except Timeout:
        return dict(skipped="another tick in progress")
    except control.Refusal as exc:
        raise core.UsageError(str(exc)) from exc
