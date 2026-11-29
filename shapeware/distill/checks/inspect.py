import json
import sys
from pathlib import Path

d = Path(sys.argv[1])
r = json.loads((d / "metrics.json").read_text())
assert set(r) == {"stage", "profile", "seed", "input", "started", "finished", "wall_s", "device", "torch", "peak_mem_bytes", "metrics"}
assert r["stage"] == "distill" and r["profile"] == "tiny" and r["device"] == "cpu"
m = r["metrics"]
assert set(m) == {"method_winning", "merge_alpha", "merge_heldout_loss", "distill_heldout_loss", "winner_heldout_loss", "heldout_texts", "distill_sequences", "distill_train_loss"}
assert (d / "DONE").read_text() == "ok\n"
assert (d / "ckpt/model_000000.pt").is_file()
assert (d / "ckpt/meta_000000.json").is_file()
assert (d / "log.txt").is_file()
print("distill structure valid")
