"""Sandbox runners. Each episode gets a session: a private work directory and a throwaway HOME.

`oci`   runs every command in a fresh container with no network (`bashy oci run --network=none`).
`local` runs commands directly on the host in a temp directory. It is NOT a sandbox: it exists for
        tests with the fake teacher only, and the stage refuses to pair it with a real model.
"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path


class SandboxError(RuntimeError):
    pass


@dataclass
class Result:
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False


def _run(argv: list[str], timeout: float, cwd: str | None = None, env: dict | None = None) -> Result:
    process = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", start_new_session=True)
    try:
        out, err = process.communicate(timeout=timeout)
        return Result(process.returncode, out, err)
    except subprocess.TimeoutExpired:
        try:
            if os.name == "nt":
                process.kill()  # no process groups on Windows
            else:
                os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, OSError):
            pass
        out, err = process.communicate()
        return Result(124, out, err, timed_out=True)


class _Session:
    def __init__(self, sandbox):
        self.sandbox = sandbox
        self.root = Path(tempfile.mkdtemp(prefix="nanopipe-sbx-")).resolve()
        (self.root / "work").mkdir()
        (self.root / "home").mkdir()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        # Tools may leave read-only files behind; make the tree removable first.
        for path in self.root.rglob("*"):
            if path.is_dir() and not path.is_symlink():
                try:
                    path.chmod(0o700)
                except OSError:
                    pass
        shutil.rmtree(self.root, ignore_errors=True)

    def run(self, script: str, timeout: float) -> Result:
        return self.sandbox._run(self.root, script, timeout)


class LocalSandbox:
    """UNSAFE: host execution in a temp directory with a temp HOME. Tests only."""

    name = "local"
    unsafe = True
    image = None

    def describe(self) -> dict:
        return {"backend": "local", "unsafe": True, "network_isolated": False, "image": None}

    def check(self) -> None:
        pass

    def session(self) -> _Session:
        return _Session(self)

    def _run(self, root: Path, script: str, timeout: float) -> Result:
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(root / "home"),
               "TMPDIR": str(root), "LANG": "C", "LC_ALL": "C"}
        return _run(["bash", "-c", script], timeout, cwd=str(root / "work"), env=env)


class OciSandbox:
    """One container per command, no network, the session directory mounted at /sandbox."""

    name = "oci"
    unsafe = False

    def __init__(self, image: str, engine: tuple[str, ...] = ("bashy", "oci"), memory: str = "1g", pids: int = 256):
        if not image:
            raise SandboxError("TRAJ_OCI_IMAGE is required for the oci sandbox")
        self.image = image
        self.engine = list(engine)
        self.memory = memory
        self.pids = pids
        self.interfaces = None

    def argv(self, root: Path, script: str, timeout: float) -> list[str]:
        return [*self.engine, "run", "--rm", "--network=none", "--cap-drop=all",
                "--security-opt=no-new-privileges", f"--pids-limit={self.pids}", f"--memory={self.memory}",
                f"--timeout={int(timeout) + 5}", "-v", f"{root}:/sandbox", "-w", "/sandbox/work",
                "-e", "HOME=/sandbox/home", "-e", "TMPDIR=/sandbox", self.image, "bash", "-c", script]

    def describe(self) -> dict:
        return {"backend": "oci", "unsafe": False, "network_isolated": self.interfaces == ["lo"],
                "interfaces": self.interfaces, "image": self.image, "network": "none"}

    def check(self) -> None:
        """Start one container and prove it has no network interface other than loopback."""
        if shutil.which(self.engine[0]) is None:
            raise SandboxError(f"{self.engine[0]} not found; the oci sandbox needs `{' '.join(self.engine)} run`")
        with self.session() as session:
            result = session.run("ls /sys/class/net", 60)
        if result.exit_code != 0:
            raise SandboxError(f"oci sandbox did not start (exit {result.exit_code}): {result.stderr.strip()[-300:]}")
        self.interfaces = sorted(result.stdout.split())
        if self.interfaces != ["lo"]:
            raise SandboxError(f"oci sandbox has network interfaces {self.interfaces}; expected only lo")

    def session(self) -> _Session:
        return _Session(self)

    def _run(self, root: Path, script: str, timeout: float) -> Result:
        # The outer timeout is a backstop; the engine's --timeout stops the container itself.
        return _run(self.argv(root, script, timeout), timeout + 30)


def make_sandbox(backend: str, image: str = ""):
    if backend == "local":
        return LocalSandbox()
    if backend == "oci":
        return OciSandbox(image)
    raise SandboxError(f"unknown sandbox backend: {backend} (use oci or local)")
