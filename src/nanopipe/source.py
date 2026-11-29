"""Fetch and expose the pinned, unmodified nanochat source tree."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIN = "92d63d4e8bb4df75c3b71618f31ddde2378b2bcd"
URL = "https://github.com/karpathy/nanochat.git"
SOURCE = ROOT / "third_party" / "nanochat"


def ensure_source(fetch: bool = False) -> Path:
    if fetch and not SOURCE.exists():
        SOURCE.parent.mkdir(parents=True, exist_ok=True)
        try:
            subprocess.run(["git", "clone", "--filter=blob:none", URL, str(SOURCE)], check=True)
        except subprocess.CalledProcessError as exc:
            raise RuntimeError("failed to fetch nanochat source") from exc
    if not SOURCE.is_dir():
        raise RuntimeError("nanochat source missing; run `nanopipe source`")
    try:
        if fetch:
            subprocess.run(["git", "-C", str(SOURCE), "checkout", "--detach", PIN], check=True)
        revision = subprocess.run(["git", "-C", str(SOURCE), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
    except subprocess.CalledProcessError as exc:
        raise RuntimeError("nanochat source is not a usable git checkout") from exc
    if revision != PIN:
        raise RuntimeError(f"nanochat source at {revision}; expected {PIN}; run `nanopipe source`")
    if str(SOURCE) not in sys.path:
        sys.path.insert(0, str(SOURCE))
    return SOURCE
