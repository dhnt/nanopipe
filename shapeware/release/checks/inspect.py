import json
import sys
from pathlib import Path

d = Path(sys.argv[1])
r = json.loads((d / "metrics.json").read_text())
assert set(r) == {"stage", "profile", "seed", "input", "started", "finished", "wall_s", "device", "torch", "peak_mem_bytes", "metrics"}
assert r["stage"] == "release" and r["profile"] == "tiny" and r["device"] == "cpu"
m = r["metrics"]
assert set(m) == {"refusal_examples", "sft_loss", "safetensors_tensors", "safetensors_bytes", "gguf_converted", "gguf_blockers", "refusal_total", "refusal_passed", "refusal_pass_rate", "benign_total", "benign_not_refused", "refusal_failures"}
assert (d / "DONE").read_text() == "ok\n"
for name in ("ckpt/model_000000.pt", "ckpt/meta_000000.json", "model.safetensors", "config.json", "gguf_status.json", "refusal_sft.jsonl", "log.txt"):
    assert (d / name).is_file(), name
assert json.loads((d / "config.json").read_text())["format"] == "safetensors"
gguf = json.loads((d / "gguf_status.json").read_text())
assert gguf["status"] == "known_gap" and gguf["converted"] is False and gguf["reasons"]
print("release structure and GGUF gap valid")
