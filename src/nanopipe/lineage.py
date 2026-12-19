"""Single-writer version journal. A single rename publishes all pointer changes."""
import hashlib
import json
import os
import shutil
from contextlib import contextmanager
from pathlib import Path

from filelock import FileLock, Timeout

from . import core


def root(profile):
    return core.home() / "versions" / profile


def read(profile):
    path = root(profile) / "index.json"
    if path.exists():
        return json.loads(path.read_bytes())
    return dict(champion=None, versions=[], events=[], training=None)


def write(profile, state):
    tmp = root(profile) / "index.tmp"
    tmp.write_text(json.dumps(state, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(root(profile) / "index.json")


@contextmanager
def writer(profile):
    path = root(profile)
    path.mkdir(parents=True, exist_ok=True)
    try:
        with FileLock(path / ".lock", timeout=0):
            yield read(profile)
    except Timeout as exc:
        raise core.UsageError("another version operation is active") from exc


def directory(profile, version):
    return root(profile) / f"v{version}"


def tokenizer_digest(profile):
    return hashlib.sha256((core.tokenizer_dir(profile) / "tokenizer.pkl").read_bytes()).hexdigest()


def require_tokenizer(profile, state):
    if state["tokenizer"] != tokenizer_digest(profile):
        raise core.UsageError("champion tokenizer changed, restore the original tokenizer")


def initialize(profile, state):
    if state["champion"] is not None:
        require_tokenizer(profile, state)
        return
    source = Path(os.environ["INCR_BASE"]) if os.getenv("INCR_BASE") else core.stage_dir("release", profile)
    if not (source / "DONE").is_file() or not any((source / "ckpt").glob("model_*.pt")):
        raise core.UsageError("increment needs a completed release or INCR_BASE run with ckpt/")
    base = directory(profile, 0)
    shutil.copytree(source / "ckpt", base / "ckpt", dirs_exist_ok=True)
    for name in ("metrics.json", "init_from.json", "DONE"):
        if (source / name).is_file():
            shutil.copyfile(source / name, base / name)
    state.update(champion=0, tokenizer=tokenizer_digest(profile))
    state["versions"].append(dict(id=0, status="base", generations=[], seen=[], parent=None,
                                  source=str(source)))
    write(profile, state)
