"""Fetch and expose the pinned, unmodified nanochat source tree."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIN = "92d63d4e8bb4df75c3b71618f31ddde2378b2bcd"
URL = "https://github.com/karpathy/nanochat.git"
SOURCE = ROOT / "third_party" / "nanochat"


def _git(args: list[str], cwd: Path | None = None) -> None:
    """Run git, or bashy's built-in git where no git executable exists (native Windows)."""
    cmd = ["git"] if shutil.which("git") else ["bashy", "git"]
    subprocess.run(cmd + args, check=True, cwd=cwd)


def _head(repo: Path) -> str:
    """The checked-out commit, read from .git without needing a git executable."""
    head = (repo / ".git" / "HEAD").read_text(encoding="utf-8").strip()
    if not head.startswith("ref: "):
        return head
    ref = head[5:]
    loose = repo / ".git" / ref
    if loose.is_file():
        return loose.read_text(encoding="utf-8").strip()
    packed = repo / ".git" / "packed-refs"
    for line in packed.read_text(encoding="utf-8").splitlines() if packed.is_file() else []:
        if line.endswith(" " + ref):
            return line.split()[0]
    raise RuntimeError(f"cannot resolve {ref} in {repo}")


def ensure_source(fetch: bool = False) -> Path:
    if fetch and not SOURCE.exists():
        SOURCE.parent.mkdir(parents=True, exist_ok=True)
        try:
            _git(["clone", URL, str(SOURCE)])
        except (subprocess.CalledProcessError, OSError) as exc:
            raise RuntimeError("failed to fetch nanochat source") from exc
    if not SOURCE.is_dir():
        raise RuntimeError("nanochat source missing; run `nanopipe source`")
    try:
        if fetch and _head(SOURCE) != PIN:
            _git(["checkout", PIN], cwd=SOURCE)
        revision = _head(SOURCE)
    except (subprocess.CalledProcessError, OSError, RuntimeError) as exc:
        raise RuntimeError("nanochat source is not a usable git checkout") from exc
    if revision != PIN:
        raise RuntimeError(f"nanochat source at {revision}; expected {PIN}; run `nanopipe source`")
    if str(SOURCE) not in sys.path:
        sys.path.insert(0, str(SOURCE))
    return SOURCE
