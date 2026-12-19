"""Versioned file/JSON calls to the repository's Bash# external adapters.

Only Bash# is launched here. Request files keep credentials and program text off argv.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from .offline import check_adapter


class AdapterError(RuntimeError):
    def __init__(self, message: str, error_type: str = "AdapterError"):
        super().__init__(message)
        self.error_type = error_type


def call(name: str, **request):
    if name not in {"sandbox", "teacher", "judge"}:
        raise ValueError(f"unknown adapter: {name}")
    check_adapter(name, request)
    adapter = Path(__file__).resolve().parents[2] / "adapters" / f"{name}.bsh"
    with tempfile.TemporaryDirectory(prefix="nanopipe-adapter-") as directory:
        source, target = Path(directory) / "request.json", Path(directory) / "response.json"
        source.write_text(json.dumps({"version": 1, "host_env": dict(os.environ), **request}), encoding="utf-8")
        env = {**os.environ, "PATH": str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", ""),
               "BASHY_HINTS": "off", "BASHPP_PYTHON": sys.executable}
        result = subprocess.run([shutil.which("bashy") or "bashy", "--bashsharp", str(adapter),
                                 str(source), str(target)], env=env, stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, encoding="utf-8", errors="replace")
        if result.returncode or not target.is_file():
            raise AdapterError(f"{name} adapter failed ({result.returncode}): {result.stderr[-500:]}")
        reply = json.loads(target.read_text(encoding="utf-8"))
        if "error" in reply:
            error = reply["error"]
            if error["type"] == "FileNotFoundError":
                raise FileNotFoundError(error["message"])
            raise AdapterError(error["message"], error["type"])
        return reply["result"]


def run(argv, *, timeout, cwd=None, env=None, cut=None, discard=False, text=False):
    return call("sandbox", operation="run", argv=list(map(str, argv)), timeout=timeout,
                cwd=str(cwd) if cwd is not None else None, env=env, cut=cut, discard=discard, text=text)
