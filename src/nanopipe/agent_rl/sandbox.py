"""Sandbox runner: every command the model issues runs in a throwaway environment.

Two backends share one interface (the same split S6 uses for trajectory generation):

- ``oci``: ``bashy oci run`` with ``--network none``, a read-only root filesystem, all
  capabilities dropped, a pids and memory limit, and a throwaway HOME bound into the
  container. Only the per-episode work directory and HOME are writable. This is the backend
  for real runs (the smoke profile on the GPU host).
- ``local``: a temporary work directory and a temporary HOME on the host with a scrubbed
  environment. It still has host and network access, so it is marked ``unsafe`` and is for
  tests only.

An episode owns one sandbox: the file system persists across turns, every command is a new
shell process in the work directory, and the whole directory is removed on close.
"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

HOST_ENV_KEYS = ("PATH",)
SANDBOX_ENV = {"LANG": "C.UTF-8", "TERM": "dumb", "BASHY_HINTS": "off", "NO_COLOR": "1"}
CONTAINER_WORK = "/work"
CONTAINER_HOME = "/sandbox-home"
CONTAINER_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"


@dataclass(frozen=True)
class SandboxResult:
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool
    wall_s: float

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.timed_out


@dataclass(frozen=True)
class SandboxConfig:
    backend: str = "local"
    shell: str = "bashy"            # interpreter for each command: bashy (Bash 5.3 + Bash#), bash or sh
    timeout_s: float = 20.0         # per command
    max_output_bytes: int = 4096    # stdout and stderr are each cut to this many bytes
    image: str = ""                 # oci only: image with the shell on PATH
    memory: str = "512m"            # oci only
    pids_limit: int = 256           # oci only
    cpus: str = "1"                 # oci only
    # Host paths mirrored read-only into the throwaway HOME at the same relative location
    # (for example ".bashy/src/bashy"). Empty by default: nothing from the host is visible.
    home_seed: tuple[str, ...] = ()
    keep: bool = False              # keep the work directory after close (debugging)

    @classmethod
    def from_profile(cls, values: dict[str, str]) -> "SandboxConfig":
        seed = tuple(p for p in values.get("AGENT_RL_HOME_SEED", "").split(":") if p)
        return cls(
            backend=values.get("AGENT_RL_SANDBOX", "local"),
            shell=values.get("AGENT_RL_SHELL", "bashy"),
            timeout_s=float(values.get("AGENT_RL_COMMAND_TIMEOUT_S", "20")),
            max_output_bytes=int(values.get("AGENT_RL_MAX_OUTPUT_BYTES", "4096")),
            image=values.get("AGENT_RL_IMAGE", ""),
            memory=values.get("AGENT_RL_SANDBOX_MEMORY", "512m"),
            pids_limit=int(values.get("AGENT_RL_SANDBOX_PIDS", "256")),
            cpus=values.get("AGENT_RL_SANDBOX_CPUS", "1"),
            home_seed=seed,
        )


class Sandbox:
    """Base class: a work directory plus a throwaway HOME, removed on close."""

    backend = "base"
    unsafe = True
    network = "host"

    def __init__(self, config: SandboxConfig):
        self.config = config
        self.root = Path(tempfile.mkdtemp(prefix="nanopipe-sandbox-"))
        self.work = self.root / "work"
        self.home = self.root / "home"
        self.tmp = self.root / "tmp"
        for d in (self.work, self.home, self.tmp):
            d.mkdir()
        self.commands = 0
        self.timeouts = 0
        self.wall_s = 0.0
        self._seed_home()

    def _seed_home(self) -> None:
        host_home = Path.home()
        for rel in self.config.home_seed:
            source = host_home / rel
            if not source.exists():
                raise FileNotFoundError(f"sandbox home seed not found: {rel}")
            target = self.home / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            self._mirror(source, target)

    def _mirror(self, source: Path, target: Path) -> None:
        raise NotImplementedError

    def argv(self, command: str) -> list[str]:
        raise NotImplementedError

    def env(self) -> dict[str, str]:
        return {**SANDBOX_ENV, "HOME": str(self.home), "TMPDIR": str(self.tmp),
                **{k: os.environ[k] for k in HOST_ENV_KEYS if k in os.environ}}

    def run(self, command: str, timeout_s: float | None = None) -> SandboxResult:
        timeout_s = self.config.timeout_s if timeout_s is None else timeout_s
        started = time.time()
        timed_out = False
        proc = subprocess.Popen(self.argv(command), cwd=self.work, env=self.env(), stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        try:
            out, err = proc.communicate(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                if os.name == "nt":
                    proc.kill()  # no process groups on Windows
                else:
                    os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, OSError):
                pass
            out, err = proc.communicate()
        wall = time.time() - started
        self.commands += 1
        self.timeouts += int(timed_out)
        self.wall_s += wall
        cut = self.config.max_output_bytes
        return SandboxResult(exit_code=proc.returncode if not timed_out else 124,
                             stdout=out[:cut].decode("utf-8", "replace"), stderr=err[:cut].decode("utf-8", "replace"),
                             timed_out=timed_out, wall_s=wall)

    def write_file(self, rel_path: str, content: str) -> None:
        path = self.work / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def read_file(self, rel_path: str) -> str | None:
        path = self.work / rel_path
        return path.read_text(encoding="utf-8") if path.is_file() else None

    def close(self) -> None:
        if not self.config.keep and self.root.exists():
            shutil.rmtree(self.root, ignore_errors=True)

    def __enter__(self) -> "Sandbox":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


class LocalSandbox(Sandbox):
    """Host process with a temp HOME and a scrubbed environment. No isolation: tests only."""

    backend = "local"
    unsafe = True
    network = "host"

    def _mirror(self, source: Path, target: Path) -> None:
        os.symlink(source, target)

    def argv(self, command: str) -> list[str]:
        return [self.config.shell, "-c", command]


class OciSandbox(Sandbox):
    """``bashy oci run`` per command: no network, read-only root, dropped capabilities."""

    backend = "oci"
    unsafe = False
    network = "none"

    def __init__(self, config: SandboxConfig):
        if not config.image:
            raise ValueError("oci sandbox needs an image (AGENT_RL_IMAGE)")
        self._seed_mounts: list[tuple[Path, str]] = []
        # On Windows the host folders reach the container through the VM's NTFS passthrough, where
        # chmod is refused; per-episode named volumes live in the VM's own filesystem instead.
        self._volumes: tuple[str, str] | None = None
        if os.name == "nt" or os.environ.get("AGENT_RL_OCI_VOLUMES") == "1":
            tag = uuid.uuid4().hex[:12]
            self._volumes = (f"nanopipe-work-{tag}", f"nanopipe-home-{tag}")
            for name in self._volumes:
                subprocess.run(["bashy", "oci", "volume", "create", name], env=self.env(),
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               check=True, timeout=60)
        super().__init__(config)

    def close(self) -> None:
        if self._volumes:
            subprocess.run(["bashy", "oci", "volume", "rm", "-f", *self._volumes], env=self.env(),
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=60)
            self._volumes = None
        super().close()

    def _mirror(self, source: Path, target: Path) -> None:
        # Bound read-only into the container at the same relative location under HOME.
        rel = target.relative_to(self.home).as_posix()
        self._seed_mounts.append((source, f"{CONTAINER_HOME}/{rel}"))

    def env(self) -> dict[str, str]:
        # The host-side container client needs PATH and its own config. On Windows, bashy oci also
        # needs the profile folders and system variables, and the run's choice of machine.
        keys = ("PATH", "HOME", "XDG_RUNTIME_DIR", "CONTAINER_HOST", "CONTAINER_CONNECTION",
                "LOCALAPPDATA", "APPDATA", "USERPROFILE", "USERNAME", "SYSTEMROOT", "SYSTEMDRIVE",
                "WINDIR", "TEMP", "TMP", "PROGRAMDATA", "PATHEXT", "COMSPEC")
        return {k: os.environ[k] for k in keys if k in os.environ}

    def argv(self, command: str) -> list[str]:
        argv = ["bashy", "oci", "run", "--rm", "--network", "none", "--read-only", "--tmpfs", "/tmp",
                "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                "--pids-limit", str(self.config.pids_limit), "--memory", self.config.memory, "--cpus", self.config.cpus,
                "-v", f"{self._volumes[0] if self._volumes else self.work}:{CONTAINER_WORK}",
                "-v", f"{self._volumes[1] if self._volumes else self.home}:{CONTAINER_HOME}", "-w", CONTAINER_WORK,
                "-e", f"HOME={CONTAINER_HOME}", "-e", f"PATH={CONTAINER_PATH}"]
        for key, value in SANDBOX_ENV.items():
            argv += ["-e", f"{key}={value}"]
        for source, dest in self._seed_mounts:
            argv += ["-v", f"{source}:{dest}:ro"]
        argv += [self.config.image, self.config.shell, "-c", command]
        return argv

    def run(self, command: str, timeout_s: float | None = None) -> SandboxResult:
        # Give the container runtime a few seconds on top of the command budget.
        timeout_s = self.config.timeout_s if timeout_s is None else timeout_s
        return super().run(command, timeout_s + 5.0)


BACKENDS = {"local": LocalSandbox, "oci": OciSandbox}


def open_sandbox(config: SandboxConfig) -> Sandbox:
    try:
        cls = BACKENDS[config.backend]
    except KeyError:
        raise ValueError(f"unknown sandbox backend: {config.backend} (expected one of {sorted(BACKENDS)})") from None
    return cls(config)


def probe_store(config: SandboxConfig, timeout_s: float = 15.0) -> SandboxResult:
    """Can ``bashy todo`` keep its store inside the throwaway HOME, quickly and offline?

    Tasks that need the todo/sprint store are skipped (and reported) when this fails, instead of
    silently scoring zero. bashy's first run in a fresh HOME currently fetches its own source and a
    Go toolchain, which a network-less sandbox cannot do.
    """
    with open_sandbox(config) as sandbox:
        return sandbox.run('bashy todo add "probe" --user >/dev/null && bashy todo list --user | grep -q probe', timeout_s)
