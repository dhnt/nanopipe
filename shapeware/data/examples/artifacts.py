"""Check that artifact files exist. Usage: artifacts.py --check PATH...

Prints `artifacts-ok` and exits 0 when every path is a file, otherwise
names the missing paths and exits 1. Plain `test -f` chains cannot be
used here: `test` is a shell builtin, so a PATH shim (as used by
mutation testing) would never intercept it.
"""
import os
import sys


def main(argv):
    if len(argv) < 3 or argv[1] != "--check":
        raise SystemExit("usage: artifacts.py --check PATH...")
    missing = [path for path in argv[2:] if not os.path.isfile(path)]
    if missing:
        print("missing: " + " ".join(missing))
        return 1
    print("artifacts-ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
