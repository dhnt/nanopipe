"""Print a nanopipe run's metrics.json to stdout.

Usage: metrics.py --json PATH

The contract checks the metrics record structurally, so this helper emits
exactly one JSON document and nothing else. Values are open in the
contract; the helper must not filter keys.
"""
import json
import sys


def main(argv):
    if len(argv) != 3 or argv[1] != "--json":
        raise SystemExit("usage: metrics.py --json PATH")
    with open(argv[2], encoding="utf-8") as handle:
        record = json.load(handle)
    json.dump(record, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main(sys.argv)
