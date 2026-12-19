"""Fetch and expose the pinned, unmodified nanochat source tree."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from .offline import OfflineError, require_online

ROOT = Path(__file__).resolve().parents[2]
PIN = "92d63d4e8bb4df75c3b71618f31ddde2378b2bcd"
URL = "https://github.com/karpathy/nanochat.git"
SOURCE = ROOT / "third_party" / "nanochat"
# R0-cleared permissive repositories usable as code training data (THIRD_PARTY.md section 1):
# checkout name -> (repository, pinned commit, licence).
CODE_REPOS = {
    "nanochat": ("karpathy/nanochat", PIN, "MIT"),
    "nanoGPT": ("karpathy/nanoGPT", "3adf61e154c3fe3fca428ad6bc3818b27a3b8291", "MIT"),
    "modded-nanogpt": ("KellerJordan/modded-nanogpt", "4ea6b937337a4889b8cfe3f38a93d120048d8f71", "MIT"),
    "trl": ("huggingface/trl", "7d3c60afefbf3f4599e96031ccdf6888457bf1f2", "Apache-2.0"),
    "datatrove": ("huggingface/datatrove", "13700b8a016cc8b03b2f8326c8409b435660c2a8", "Apache-2.0"),
    "verl": ("volcengine/verl", "22a8903ae6e661adc19ea9f8af2b9397eb5773c9", "Apache-2.0"),
    "llama.cpp": ("ggml-org/llama.cpp", "918fe468dbaae80bcdaf975c1b368023f2578ead", "MIT"),
    "bashy": ("qiangli/bashy", "5715541607b6cbed79375451c761097dabbdd926", "BSD-3-Clause"),
}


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
        require_online(f"nanochat source {PIN}")
        SOURCE.parent.mkdir(parents=True, exist_ok=True)
        try:
            _git(["clone", URL, str(SOURCE)])
        except (subprocess.CalledProcessError, OSError) as exc:
            raise RuntimeError("failed to fetch nanochat source") from exc
    if not SOURCE.is_dir():
        raise RuntimeError("nanochat source missing; run `nanopipe source`")
    try:
        if fetch and _head(SOURCE) != PIN:
            require_online(f"nanochat source {PIN}")
            _git(["checkout", PIN], cwd=SOURCE)
        revision = _head(SOURCE)
    except OfflineError:
        raise
    except (subprocess.CalledProcessError, OSError, RuntimeError) as exc:
        raise RuntimeError("nanochat source is not a usable git checkout") from exc
    if revision != PIN:
        raise RuntimeError(f"nanochat source at {revision}; expected {PIN}; run `nanopipe source`")
    if str(SOURCE) not in sys.path:
        sys.path.insert(0, str(SOURCE))
    return SOURCE


def code_repo_names(value: str | None) -> list[str]:
    """Parse DATA_CODE_REPOS (comma list of CODE_REPOS names; default: nanochat only)."""
    names = [n.strip() for n in (value or "nanochat").split(",") if n.strip()]
    unknown = [n for n in names if n not in CODE_REPOS]
    if unknown or len(set(names)) != len(names):
        raise RuntimeError(f"DATA_CODE_REPOS: unknown or repeated repository: {unknown or names}")
    return names


def code_repo(name: str, fetch: bool = False) -> Path:
    """The checkout of one cleared repository at its pinned commit (fetched shallow on request)."""
    repo, pin, _ = CODE_REPOS[name]
    if name == "nanochat":
        return ensure_source(fetch)
    path = SOURCE.parent / name
    try:
        if fetch and not (path.is_dir() and _head(path) == pin):
            require_online(f"code repository {repo}@{pin}")
            path.mkdir(parents=True, exist_ok=True)
            if not (path / ".git").exists():
                _git(["init", "-q"], cwd=path)
                _git(["remote", "add", "origin", f"https://github.com/{repo}.git"], cwd=path)
            _git(["fetch", "-q", "--depth", "1", "origin", pin], cwd=path)
            _git(["checkout", "-q", "--detach", pin], cwd=path)
        revision = _head(path) if path.is_dir() else None
    except OfflineError:
        raise
    except (subprocess.CalledProcessError, OSError, RuntimeError) as exc:
        raise RuntimeError(f"failed to fetch {repo} at {pin}") from exc
    if revision != pin:
        raise RuntimeError(f"{repo} checkout missing or not at {pin}; run `nanopipe source --profile <profile>`")
    return path
