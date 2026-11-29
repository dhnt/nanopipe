"""Small, stable command-line surface."""
import argparse
import json
import sys
from .core import STAGES, UsageError, fixture, profile_values, run_stage, stage_dir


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
    for name in ("chat", "serve", "stop"):
        sub.add_parser(name)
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
            if args.stage not in {s["name"] for s in STAGES}:
                raise UsageError(f"unknown stage: {args.stage}")
            return run_stage(args.stage, args.profile, args.seed)
        raise UsageError(f"{args.command}: not implemented")
    except (UsageError, RuntimeError) as exc:
        print(f"nanopipe: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
