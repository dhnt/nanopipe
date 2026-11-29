"""Small, stable command-line surface."""
import argparse
import json
import sys
from .core import STAGES, UsageError, fixture, profile_values, run_stage, stage_dir


def run_stage_file(name: str, profile: str, seed=None) -> int:
    """Run one stage through its Bash# file, the single entry point for every stage."""
    import shutil
    import subprocess
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    matches = sorted((root / "stages").glob(f"*-{name}.bsh"))
    if name not in {s["name"] for s in STAGES} and not matches:
        raise UsageError(f"unknown stage: {name}")
    if len(matches) != 1:
        raise UsageError(f"{name}: expected one stage file, found {len(matches)}")
    bashy = shutil.which("bashy")
    if bashy is None:
        raise UsageError("bashy is required on PATH to run stage files")
    # Forward slashes: the stage file sources "$(dirname "$0")/common.bsh", and dirname does not
    # understand backslash paths on Windows.
    cmd = [bashy, "--bashsharp", matches[0].as_posix(), "--profile", profile]
    if seed is not None:
        cmd += ["--seed", str(seed)]
    return subprocess.call(cmd, cwd=root)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="nanopipe")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("source")
    stages = sub.add_parser("stages")
    stages.add_argument("--json", action="store_true")
    status = sub.add_parser("status")
    status.add_argument("--profile", default="tiny")
    status.add_argument("--json", action="store_true")
    fix = sub.add_parser("fixture")
    fix.add_argument("--profile", required=True)
    run = sub.add_parser("run")
    run.add_argument("stage")
    run.add_argument("--profile", required=True)
    run.add_argument("--seed", type=int)
    ev = sub.add_parser("eval")
    ev.add_argument("run_dir")
    ev.add_argument("--json", action="store_true")
    ev.add_argument("--profile", default="tiny")
    chat_p = sub.add_parser("chat")
    chat_p.add_argument("prompt", nargs="?", default="")
    chat_p.add_argument("--profile", default="tiny")
    chat_p.add_argument("--max-tokens", type=int, default=32)
    serve_p = sub.add_parser("serve")
    serve_p.add_argument("--profile", default="tiny")
    serve_p.add_argument("--host", default="127.0.0.1")
    serve_p.add_argument("--port", type=int, default=8765)
    stop_p = sub.add_parser("stop")
    stop_p.add_argument("--profile", default="tiny")
    args = parser.parse_args(argv)
    try:
        if args.command == "source":
            from .source import ensure_source
            ensure_source(fetch=True)
            return 0
        if args.command == "stages":
            if args.json:
                print(json.dumps({"stages": STAGES}))
            else:
                for stage in STAGES:
                    print(f'{stage["number"]:02d} {stage["name"]}')
            return 0
        if args.command == "status":
            profile_values(args.profile)
            entries = [{"number": s["number"], "name": s["name"], "done": (stage_dir(s["name"], args.profile) / "DONE").is_file()} for s in STAGES]
            if args.json:
                print(json.dumps({"profile": args.profile, "stages": entries}))
            else:
                for entry in entries:
                    print(f'{entry["number"]:02d} {entry["name"]}: {"DONE" if entry["done"] else "pending"}')
            return 0
        if args.command == "fixture":
            fixture(args.profile)
            return 0
        if args.command == "run":
            return run_stage_file(args.stage, args.profile, args.seed)
        if args.command == "chat":
            from .stages.release import chat as release_chat
            print(release_chat(args.profile, args.prompt, args.max_tokens))
            return 0
        if args.command == "serve":
            from .stages.release import serve as release_serve
            print(json.dumps(release_serve(args.profile, args.host, args.port)))
            return 0
        if args.command == "stop":
            from .stages.release import stop as release_stop
            print(json.dumps(release_stop(args.profile)))
            return 0
        if args.command == "eval":
            from .stages.eval import run as eval_run
            return eval_run(args.profile, run_dir=args.run_dir, quiet=not args.json)
        raise UsageError(f"{args.command}: not implemented")
    except (UsageError, RuntimeError) as exc:
        __import__("nanopipe.core", fromlist=["report_error"]).report_error(exc)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
