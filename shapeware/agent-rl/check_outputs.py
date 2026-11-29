"""Check the output of a single tiny run against its observed layout."""
import json
import os
import sys
from pathlib import Path

layout = json.loads(Path(sys.argv[1]).read_text())
runs = Path(os.environ["NANOPIPE_HOME"]) / "runs" / "tiny"
output = runs / layout["stage"]
for name in layout["files"]:
    path = output / name
    if not path.is_file() or not path.stat().st_size:
        sys.exit(f"missing or empty output: {name}")

record = json.loads((output / "metrics.json").read_text())
if set(record) != set(layout["envelope"]):
    sys.exit(f"unexpected metrics envelope: {sorted(record)}")
if not isinstance(record["metrics"], dict):
    sys.exit("metrics must be an object")
missing = set(layout["metrics"]).difference(record["metrics"])
if missing:
    sys.exit(f"missing stage metrics: {sorted(missing)}")
if (record["stage"], record["profile"], record["device"]) != (layout["stage"][3:], "tiny", "cpu"):
    sys.exit("unexpected stage, profile or device")
if Path(record["input"]).resolve() != (runs / layout["predecessor"]).resolve():
    sys.exit("unexpected predecessor")
if record["metrics"]["sandbox"]["backend"] != "local":
    sys.exit("expected the tiny local sandbox")
print("complete")
