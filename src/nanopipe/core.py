"""Shared stage paths, fixture, checkpoint and run artifact contract."""
from __future__ import annotations

import json
import math
import os
import shutil
import sys
import time
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .source import ROOT, ensure_source

STAGES = json.loads(Path(os.environ.get("NANOPIPE_STAGE_REGISTRY", ROOT / "stages/stages.yaml")).read_text(encoding="utf-8"))["stages"]
BY_NAME = {stage["name"]: stage for stage in STAGES}


def report_error(exc: BaseException) -> None:
    """One error line for the user; the full traceback too when NANOPIPE_DEBUG is set."""
    if os.environ.get("NANOPIPE_DEBUG"):
        import traceback
        traceback.print_exception(exc)
    print(f"nanopipe: {exc}", file=sys.stderr)


class UsageError(Exception):
    pass


def home() -> Path:
    return Path(os.environ.get("NANOPIPE_HOME", "./.nanopipe"))


OVERRIDE_PREFIXES = tuple(s["name"].upper().replace("-", "_") + "_" for s in STAGES) + ("TRAJ_", "MODEL_", "INCR_")


def profile_values(name: str) -> dict[str, str]:
    path = ROOT / "profiles" / f"{name}.env"
    if not path.is_file():
        raise UsageError(f"unknown profile: {name}")
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            if "=" not in line:
                raise UsageError(f"invalid profile line: {line}")
            key, value = line.split("=", 1)
            values[key] = value
    # An environment variable overrides the profile for any key the profile names, and for any
    # stage-prefixed key (so a run can set, say, RM_JUDGE_MODEL without editing the profile).
    for key, value in os.environ.items():
        if value and (key in values or key.startswith(OVERRIDE_PREFIXES)):
            values[key] = value
    for key in ("DEPTH", "SEQ_LEN", "TOKENS", "STEPS", "BATCH_SIZE", "SEED", "DEVICE"):
        if key not in values:
            raise UsageError(f"profile {name} missing {key}")
    if values["DEVICE"] not in ("auto", "cpu", "cuda"):
        raise UsageError("DEVICE must be auto, cpu or cuda")
    return values


def stage_dir(name: str, profile: str) -> Path:
    stage = BY_NAME[name]
    # Bash# resolves the selected chain. Older per-stage modules ask for their
    # historical predecessor by name; an omitted checkpoint points at the
    # resolved predecessor supplied by the Bash# runner.
    selected = os.environ.get("NANOPIPE_SELECTED_STAGES", "")
    alias = os.environ.get("NANOPIPE_RESOLVED_INPUT", "")
    current = os.environ.get("NANOPIPE_CURRENT_STAGE", "")
    if alias and current and name != current and stage["kind"] == "checkpoint" and f",{name}," not in selected:
        return Path(alias)
    return home() / "runs" / profile / f'{stage["number"]}-{name}'


def data_dir(profile: str) -> Path:
    return home() / "data" / profile


def tokenizer_dir(profile: str) -> Path:
    return home() / "tokenizer" / profile


def checkpoint_dir(name: str, profile: str) -> Path:
    return stage_dir(name, profile) / "ckpt"


def _prepare_loader(profile: str) -> None:
    # nanochat's loader gets its tokenizer from NANOCHAT_BASE_DIR/tokenizer.
    base = home().resolve() / "nanochat" / profile
    target = base / "tokenizer"
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy2(tokenizer_dir(profile) / "tokenizer.pkl", target / "tokenizer.pkl")
    os.environ["NANOCHAT_BASE_DIR"] = str(base)


def load_checkpoint(name: str, profile: str, device="cpu"):
    ensure_source()
    import torch
    from nanochat.checkpoint_manager import build_model, find_last_step
    _prepare_loader(profile)
    path = checkpoint_dir(name, profile)
    return build_model(str(path), find_last_step(str(path)), torch.device(device), "eval")


def save_checkpoint(name: str, profile: str, model, meta: dict) -> None:
    ensure_source()
    from nanochat.checkpoint_manager import save_checkpoint as nanochat_save
    nanochat_save(str(checkpoint_dir(name, profile)), 0, model.state_dict(), None, meta)


# ---------------------------------------------------------------- trace and progress
# Every stage keeps an append-only trace.jsonl (start, progress, end, fail) and, while a loop runs, an
# atomically replaced progress.json, in NANOPIPE_HOME/trace/<profile>/<NN>-<stage>/ (beside ui-state/,
# not in runs/: the run directory's file set is part of every stage contract). Writing them never
# fails a stage: a full disk costs the trace, not a multi-hour run.

def trace_dir(name: str, profile: str) -> Path:
    return home() / "trace" / profile / f'{BY_NAME[name]["number"]}-{name}'


def _stamp(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()


def trace_event(directory: Path, event: str, **fields) -> None:
    """Append one event line to ``directory/trace.jsonl`` (a stage's ``trace_dir``)."""
    ts = time.time()
    line = json.dumps({"time": _stamp(ts), "ts": ts, "event": event, **fields}, default=str)
    try:
        Path(directory).mkdir(parents=True, exist_ok=True)
        with open(Path(directory) / "trace.jsonl", "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    except OSError as exc:
        print(f"nanopipe: trace: {exc}", file=sys.stderr, flush=True)


def _duration(seconds: float | None) -> str:
    if seconds is None:
        return "-"
    minutes = int(seconds // 60)
    return f"{minutes // 60}h{minutes % 60:02d}m" if minutes >= 60 else f"{minutes}m{int(seconds % 60):02d}s"


def _value(value):
    """A report value as a plain number; a tensor is read (and synced) only here, when a report is due."""
    if callable(value):
        value = value()
    if hasattr(value, "detach"):
        value = value.detach().float().item()
    if isinstance(value, float) and value != value or value in (float("inf"), float("-inf")):
        return str(value)  # JSON has no NaN or infinity; keep the fact readable
    return value


class _Tracer:
    """Progress state of one running stage; see ``progress``."""

    def __init__(self, name: str, profile: str, directory: Path):
        self.name, self.profile, self.directory = name, profile, Path(directory)
        self.interval = float(os.environ.get("NANOPIPE_PROGRESS_S") or 60)
        self.started = time.monotonic()
        self.series = None          # (phase, total) of the loop being reported
        self.base = (0, 0.0)        # (step, monotonic time) at the first call of the series
        self.last = None            # monotonic time of the last report
        self.control_every = float(os.environ.get("NANOPIPE_CONTROL_S") or 2)
        self.control_at = None      # monotonic time of the last control-file check
        self.step = None            # the last reported step

    def control(self, now: float) -> str | None:
        """The pending control request, read from the control file at most every NANOPIPE_CONTROL_S."""
        if self.control_at is not None and now - self.control_at < self.control_every:
            return None
        self.control_at = now
        try:
            word = (self.directory / "control").read_text(encoding="utf-8").strip()
        except OSError:
            return None
        return word if word in ("pause", "stop") else None

    def progress(self, step: int, total: int, loss=None, phase: str | None = None, **metrics) -> str | None:
        now = time.monotonic()
        self.step = step
        control = self.control(now)
        if (phase, total) != self.series:
            self.series, self.base, self.last = (phase, total), (step, now), None
        if self.last is not None and step < total and now - self.last < self.interval and control is None:
            return None
        self.last = now
        done, at = step - self.base[0], now - self.base[1]
        rate = done / at if done > 0 and at > 0 else None
        record = {"stage": self.name, "profile": self.profile, **({"phase": phase} if phase else {}),
                  "step": step, "total": total, "loss": _value(loss),
                  "steps_per_s": rate, "eta_s": (total - step) / rate if rate else None,
                  "elapsed_s": now - self.started,
                  **{key: _value(value) for key, value in metrics.items()}}
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            temp = self.directory / "progress.json.tmp"
            temp.write_text(json.dumps({"time": _stamp(time.time()), **record}, default=str) + "\n", encoding="utf-8")
            os.replace(temp, self.directory / "progress.json")
        except OSError as exc:
            print(f"nanopipe: progress: {exc}", file=sys.stderr, flush=True)
        trace_event(self.directory, "progress", **record)
        loss_text = f" loss={record['loss']:.4f}" if isinstance(record["loss"], (int, float)) else ""
        rate_text = f" {rate:.3g} steps/s" if rate else ""
        print(f"nanopipe: {self.name}{f' {phase}' if phase else ''} step {step}/{total}{loss_text}{rate_text}"
              f" eta={_duration(record['eta_s'])}", file=sys.stderr, flush=True)
        return control


_TRACERS: list[_Tracer] = []


def progress(step: int, total: int, loss=None, **metrics) -> str | None:
    """Report loop progress of the running stage: ``step`` of ``total`` done.

    Writes progress.json, a ``progress`` trace event and one stderr line, at most once per
    NANOPIPE_PROGRESS_S seconds (default 60), always on the first call of a loop (a new
    ``phase`` or ``total``) and on the last step. ``loss`` and metric values may be tensors or
    callables; they are read only when a report is due. Outside a stage run it does nothing.
    Call it once per step: it is cheap when no report is due.

    Returns the loop's control request: "pause" or "stop" once ``nanopipe pause|stop STAGE`` has
    written the stage's ``control`` file (read at most every NANOPIPE_CONTROL_S seconds, default 2),
    else None. The loop hands it to ``act`` at a point where its state is consistent.
    """
    return _TRACERS[-1].progress(step, total, loss, **metrics) if _TRACERS else None


class StageControl(BaseException):
    """A stage leaves its loop on request: ``paused`` (exit 75, resume point saved) or ``stopped``
    (exit 76). A BaseException, so a loop's own ``except Exception`` never swallows it."""

    CODES = {"paused": 75, "stopped": 76}

    def __init__(self, state: str, requested: str, resumable: bool):
        super().__init__(f"{state} on request ({requested})")
        self.state, self.requested, self.resumable = state, requested, resumable
        self.code = self.CODES[state]


def act(control: str | None, save=None) -> None:
    """Act on a ``progress`` control request at a consistent point of a loop.

    ``save`` writes the loop's resume point; a loop that passes one is resumable, and its pause
    ends as ``paused``. A loop without one treats pause as stop (it reruns from the start)."""
    if control is None:
        return
    if save is not None:
        save()  # a stop keeps the resume point too: it is cheap, and resume can use it
    state = "paused" if control == "pause" and save is not None else "stopped"
    raise StageControl(state, control, save is not None)


def controlled(entry):
    """Decorate a stage entry point: a pause or stop becomes its exit status (75 or 76)."""
    import functools

    @functools.wraps(entry)
    def wrapper(*args, **kwargs):
        try:
            return entry(*args, **kwargs)
        except StageControl as exc:
            return exc.code
    return wrapper


def _on_terminate(signum, frame):
    # ``nanopipe stop STAGE --now``: leave at once, between two bytecodes, without a resume point.
    raise StageControl("stopped", "stop --now", False)


@contextmanager
def stage_trace(name: str, profile: str, **start):
    """Trace one stage run: ``start`` now, then ``end`` (wall_s) or ``fail`` (the error), appended
    to the stage's ``trace_dir``/trace.jsonl, which survives reruns and resumes. Inside, ``progress``
    reports to this stage. A nested trace of the same stage (a stage entry point inside the shared
    runner) adds no second start/end."""
    directory = trace_dir(name, profile).resolve()
    outer = all(t.directory != directory for t in _TRACERS)
    tracer = _Tracer(name, profile, directory)
    _TRACERS.append(tracer)
    started = time.time()
    previous_handler = installed = None
    if outer:
        trace_event(directory, "start", stage=name, profile=profile, pid=os.getpid(),
                    impl=os.environ.get("NANOPIPE_IMPL") or "default", **start)
        import signal
        import threading
        if hasattr(signal, "SIGTERM") and threading.current_thread() is threading.main_thread():
            previous_handler, installed = signal.signal(signal.SIGTERM, _on_terminate), True
    try:
        yield tracer
        if outer:
            trace_event(directory, "end", stage=name, profile=profile, wall_s=time.time() - started)
    except StageControl as exc:
        if outer:
            trace_event(directory, exc.state, stage=name, profile=profile, wall_s=time.time() - started,
                        requested=exc.requested, resumable=exc.resumable,
                        **({"step": tracer.step} if tracer.step is not None else {}))
            (directory / "control").unlink(missing_ok=True)
            print(f"nanopipe: {name}: {exc.state}" + (" (resume point saved)" if exc.resumable else
                  " (not resumable: resume reruns it from the start)"), file=sys.stderr, flush=True)
        raise
    except BaseException as exc:
        if outer:
            trace_event(directory, "fail", stage=name, profile=profile, wall_s=time.time() - started,
                        error_type=type(exc).__name__, error=str(exc)[:2000])
        raise
    finally:
        _TRACERS.remove(tracer)
        if installed:
            import signal
            signal.signal(signal.SIGTERM, previous_handler if previous_handler is not None else signal.SIG_DFL)


def finite_json(value):
    """Return value with every NaN or infinite float replaced by None, so json.dumps writes valid JSON.

    Stages use NaN as an "empty" marker (a mean over no steps). JSON has no NaN: jq, the UI and the cloud status
    refuse such a file, so metrics.json records null instead.
    """
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: finite_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [finite_json(item) for item in value]
    return value


@contextmanager
def stage_run(name: str, profile: str, seed: int, input_path: Path, device: str):
    import torch
    directory = stage_dir(name, profile)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "DONE").unlink(missing_ok=True)
    (directory / "log.txt").unlink(missing_ok=True)
    started_ts = time.time()
    metrics = {}
    with stage_trace(name, profile, seed=seed, input=str(input_path), device=device):
        try:
            yield metrics
            finished_ts = time.time()
            record = {
                "stage": name, "profile": profile, "seed": seed, "input": str(input_path),
                "started": datetime.fromtimestamp(started_ts, timezone.utc).isoformat(),
                "finished": datetime.fromtimestamp(finished_ts, timezone.utc).isoformat(),
                "wall_s": finished_ts - started_ts, "device": device,
                "torch": torch.__version__,
                "peak_mem_bytes": torch.cuda.max_memory_allocated() if device == "cuda" else 0,
                "metrics": {"impl": os.environ["NANOPIPE_IMPL"], **metrics}
                if os.environ.get("NANOPIPE_IMPL") not in (None, "default") else metrics,
            }
            if not (directory / "log.txt").is_file():  # a stage implementation may write its own
                summary = "contract stub completed" if metrics.get("stub") else "completed"
                (directory / "log.txt").write_text(f"{name} {summary}\n", encoding="utf-8")
            (directory / "metrics.json").write_text(json.dumps(finite_json(record), indent=2, allow_nan=False) + "\n", encoding="utf-8")
            (directory / "DONE").write_text("ok\n", encoding="utf-8")
        except BaseException:
            (directory / "DONE").unlink(missing_ok=True)
            raise


FIXTURE_TEXT = [
    "A small model reads a short document and predicts the next word.",
    "The bash shell runs commands. A test checks the output of a command.",
    "A pipeline has data, tokenizer, model, evaluation, and release stages.",
    "A good program reports errors clearly and records its results.",
] * 16


def fixture(profile: str) -> None:
    if profile != "tiny":
        raise UsageError("fixture is limited to the tiny CPU profile")
    values = profile_values(profile)
    ensure_source()
    import pyarrow as pa
    import pyarrow.parquet as pq
    import torch
    from nanochat.gpt import GPT, GPTConfig
    from nanochat.tokenizer import RustBPETokenizer

    data = data_dir(profile)
    data.mkdir(parents=True, exist_ok=True)
    for i, rows in enumerate((FIXTURE_TEXT[:-4], FIXTURE_TEXT[-4:])):
        pq.write_table(pa.table({"text": rows}), data / f"shard_{i:05d}.parquet")
    (data / "manifest.json").write_text(json.dumps({"shards": ["shard_00000.parquet", "shard_00001.parquet"], "fixture": True}) + "\n", encoding="utf-8")
    tok = RustBPETokenizer.train_from_iterator(iter(FIXTURE_TEXT), 512)
    tok.save(str(tokenizer_dir(profile)))
    # A small real GPT, initialized and saved through nanochat's checkpoint manager.
    torch.manual_seed(int(values["SEED"]))
    config = GPTConfig(sequence_len=int(values["SEQ_LEN"]), vocab_size=tok.get_vocab_size(),
                       n_layer=int(values["DEPTH"]), n_head=2, n_kv_head=2, n_embd=48,
                       window_pattern="L")
    with torch.device("meta"):
        model = GPT(config)
    model.to_empty(device="cpu")
    model.init_weights()
    meta = {"model_config": asdict(config), "fixture": True}
    for stage in STAGES:
        name = stage["name"]
        directory = stage_dir(name, profile)
        directory.mkdir(parents=True, exist_ok=True)
        if stage["kind"] == "checkpoint":
            save_checkpoint(name, profile, model, meta)
        if stage.get("fixture_hook"):
            import importlib
            module, function = stage["fixture_hook"].split(":", 1)
            getattr(importlib.import_module(module), function)(profile, model, meta)
        (directory / "DONE").write_text("fixture\n", encoding="utf-8")


def stage_handler(name: str):
    """A stage implementation, if `nanopipe.stages.<name>` ships one, else None.

    A stage module opts in by exporting
    `run_stage(profile, seed, device, input_path, values, metrics)`, called
    inside `stage_run` in place of the contract stub. The stub stays the
    fallback for stages whose story has not landed yet.
    """
    import importlib
    import importlib.util

    target = f"{__package__}.stages.{name.replace('-', '_')}"
    try:
        if importlib.util.find_spec(target) is None:
            return None
    except ModuleNotFoundError:
        return None
    return getattr(importlib.import_module(target), "run_stage", None)


def _input_path(name: str, profile: str) -> Path:
    resolved = os.environ.get("NANOPIPE_RESOLVED_INPUT")
    if resolved and os.environ.get("NANOPIPE_CURRENT_STAGE") == name:
        return Path(resolved)
    stage = BY_NAME[name]
    if stage["kind"] == "data":
        return home()
    if stage["kind"] == "tokenizer":
        return data_dir(profile)
    if "checkpoint" not in stage["consumes"]:
        return tokenizer_dir(profile)
    previous = [s for s in STAGES if s["order"] < stage["order"] and s["kind"] == "checkpoint"]
    return stage_dir(previous[-1]["name"], profile) if previous else home()


@controlled
def run_stage(name: str, profile: str, seed: int | None = None) -> int:
    try:
        if name not in BY_NAME:
            raise UsageError(f"unknown stage: {name}")
        values = profile_values(profile)
        seed = int(values["SEED"]) if seed is None else int(seed)
        input_path = _input_path(name, profile)
        (stage_dir(name, profile) / "DONE").unlink(missing_ok=True)
        stage = BY_NAME[name]
        if stage["kind"] == "tokenizer" and not (input_path / "manifest.json").is_file():
            raise UsageError(f"{name}: missing data input")
        if stage["kind"] == "checkpoint" and "checkpoint" not in stage["consumes"]:
            if not (tokenizer_dir(profile) / "tokenizer.pkl").is_file() or not (data_dir(profile) / "manifest.json").is_file():
                raise UsageError(f"{name}: missing tokenizer or data input")
        elif ("checkpoint" in stage["consumes"] and not str(input_path).startswith(("hf:", "local:"))
              and not (input_path / "DONE").is_file()):
            raise UsageError(f"{name}: missing input DONE: {input_path / 'DONE'}")
        if stage["kind"] == "checkpoint":
            ensure_source()
        from .device import resolve_device
        device = str(resolve_device(values["DEVICE"]))
        handler = stage_handler(name)
        if handler is None:
            raise UsageError(f"{name}: no stage handler")
        with stage_run(name, profile, seed, input_path, device) as metrics:
            handler(profile=profile, seed=seed, device=device, input_path=input_path,
                    values=values, metrics=metrics)
        return 0
    except (UsageError, ValueError, RuntimeError, FileNotFoundError, ImportError, OSError) as exc:
        report_error(exc)
        return 2
    except Exception as exc:  # an unexpected error is a defect: show where, and exit 1 (not the shell's accidental 2)
        import traceback
        traceback.print_exception(exc)
        print(f"nanopipe: {name}: unexpected {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
