"""H1 bounded ROCm training probe (nanochat-shaped block, self-contained).

Trains a ~10M-parameter decoder for a fixed number of steps on random tokens and
reports throughput, memory and the slowest step. It aborts as soon as any single
step takes longer than STEP_ABORT_S (far below the 2 s Windows TDR limit), and it
never retries.
"""
import json, os, sys, time, math
import torch
import torch.nn as nn
import torch.nn.functional as F

STEPS = int(os.environ.get("H1_STEPS", "200"))
SEQ = int(os.environ.get("H1_SEQ", "512"))
BATCH = int(os.environ.get("H1_BATCH", "8"))
DEPTH = int(os.environ.get("H1_DEPTH", "4"))
DIM = int(os.environ.get("H1_DIM", "256"))
VOCAB = int(os.environ.get("H1_VOCAB", "32768"))
STEP_ABORT_S = float(os.environ.get("H1_STEP_ABORT_S", "1.0"))


class RMSNorm(nn.Module):
    def forward(self, x):
        return F.rms_norm(x, (x.size(-1),))


class Block(nn.Module):
    def __init__(self, d, h):
        super().__init__()
        self.h = h
        self.qkv = nn.Linear(d, 3 * d, bias=False)
        self.proj = nn.Linear(d, d, bias=False)
        self.fc = nn.Linear(d, 4 * d, bias=False)
        self.out = nn.Linear(4 * d, d, bias=False)
        self.n1, self.n2 = RMSNorm(), RMSNorm()

    def forward(self, x):
        B, T, C = x.shape
        q, k, v = self.qkv(self.n1(x)).split(C, dim=2)
        q, k, v = (t.view(B, T, self.h, C // self.h).transpose(1, 2) for t in (q, k, v))
        q, k = F.rms_norm(q, (q.size(-1),)), F.rms_norm(k, (k.size(-1),))
        y = F.scaled_dot_product_attention(q, k, v, is_causal=True)
        x = x + self.proj(y.transpose(1, 2).contiguous().view(B, T, C))
        return x + self.out(F.relu(self.fc(self.n2(x))).square())


class GPT(nn.Module):
    def __init__(self):
        super().__init__()
        self.emb = nn.Embedding(VOCAB, DIM)
        self.blocks = nn.ModuleList(Block(DIM, max(1, DIM // 64)) for _ in range(DEPTH))
        self.norm = RMSNorm()
        self.head = nn.Linear(DIM, VOCAB, bias=False)

    def forward(self, idx, tgt):
        x = self.emb(idx)
        for b in self.blocks:
            x = b(x)
        logits = self.head(self.norm(x)).float()
        return F.cross_entropy(logits.reshape(-1, logits.size(-1)), tgt.reshape(-1))


def main():
    out = {"ok": False}
    if not torch.cuda.is_available():
        out["error"] = "no HIP/CUDA device"
        print(json.dumps(out)); return 3
    dev = torch.device("cuda")
    out["torch"] = torch.__version__
    out["hip"] = getattr(torch.version, "hip", None)
    out["device"] = torch.cuda.get_device_name(0)
    props = torch.cuda.get_device_properties(0)
    out["device_total_mem_gb"] = round(props.total_memory / 2**30, 1)
    bf16 = torch.cuda.is_bf16_supported()
    out["bf16"] = bf16
    torch.manual_seed(0)
    model = GPT().to(dev)
    out["params_m"] = round(sum(p.numel() for p in model.parameters()) / 1e6, 2)
    opt = torch.optim.AdamW(model.parameters(), lr=3e-4, betas=(0.9, 0.95), weight_decay=0.1)
    ctx = torch.autocast("cuda", dtype=torch.bfloat16) if bf16 else torch.autocast("cuda", enabled=False)
    torch.cuda.reset_peak_memory_stats()
    times, losses = [], []
    t_all = time.time()
    for step in range(STEPS):
        idx = torch.randint(0, VOCAB, (BATCH, SEQ + 1), device=dev)
        t0 = time.time()
        with ctx:
            loss = model(idx[:, :-1], idx[:, 1:])
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step(); opt.zero_grad(set_to_none=True)
        torch.cuda.synchronize()
        dt = time.time() - t0
        times.append(dt); losses.append(float(loss))
        if dt > STEP_ABORT_S and step > 2:   # first steps include warm-up/compile of kernels
            out["error"] = f"step {step} took {dt:.3f}s > {STEP_ABORT_S}s; aborted, no retry"
            break
    wall = time.time() - t_all
    steady = times[3:] or times
    out.update({
        "steps_done": len(times), "seq": SEQ, "batch": BATCH, "depth": DEPTH, "dim": DIM,
        "wall_s": round(wall, 2),
        "tok_per_s_steady": round(BATCH * SEQ / (sum(steady) / len(steady))),
        "step_s_max": round(max(times), 3), "step_s_max_steady": round(max(steady), 3),
        "step_s_median": round(sorted(steady)[len(steady) // 2], 4),
        "peak_mem_gb": round(torch.cuda.max_memory_allocated() / 2**30, 2),
        "loss_first": round(losses[0], 3), "loss_last": round(losses[-1], 3),
        "finite": all(math.isfinite(x) for x in losses),
    })
    out["ok"] = "error" not in out and out["finite"] and len(times) == STEPS
    print(json.dumps(out))
    return 0 if out["ok"] else 4


if __name__ == "__main__":
    sys.exit(main())
