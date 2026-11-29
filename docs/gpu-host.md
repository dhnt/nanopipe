# GPU host: setup and safety (H1)

**Venue:** a Strix Halo class Windows machine with a Radeon 8060S iGPU (gfx1151) and unified memory. Native Windows
is used first. Measured 2026-11-28.

## Working setup

- Python 3.12, uv-managed, in a dedicated virtual environment under the user's local app-data directory.
- AMD's Windows ROCm 7.2 wheels from `https://repo.radeon.com/rocm/windows/rocm-rel-7.2/`:
  - `rocm_sdk_core-7.2.0.dev0`, `rocm_sdk_libraries_custom-7.2.0.dev0` and
    `torch-2.9.1+rocmsdk20260116` (cp312, win_amd64), installed with `uv pip install --no-deps`.
  - Then torch's pure-Python dependencies from PyPI: numpy, filelock, typing-extensions, sympy, networkx,
    jinja2, fsspec, setuptools.
  - Then the `rocm-7.2.0.dev0` metapackage (an sdist), installed with the venv's own pip using `--no-deps`.
- **Install order matters.** The torch wheel requires `rocm[libraries]==7.2.0.dev0`, which uv cannot resolve from
  those URLs. Installing everything in one resolver run fails with "No solution found".
- PyTorch sees the iGPU through the `cuda` API: `torch.cuda.is_available()` is true, and the device is
  `AMD Radeon(TM) 8060S Graphics` with **99.7 GB** visible. bf16 is supported.
- Attention: `scaled_dot_product_attention`. The flash and memory-efficient kernels warn that they are experimental
  on this GPU (they can be enabled with `TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL=1`); the default math path is
  used. No fp8. Single process; use gloo, not NCCL.

## Bounded probe (H1)

The probe trains a nanochat-shaped decoder (RMSNorm, QK-norm, ReLU² MLP, SDPA, AdamW, bf16 autocast) on random
tokens. It aborts the moment any step after warm-up exceeds 1 s, and it never retries.

| Setting | Value |
|---|---|
| Model | 4 layers × 256 wide, vocabulary 32,768, **19.9M parameters** (mostly embeddings) |
| Steps × batch × sequence | 200 × 8 × 512 |
| Steady throughput | **47,007 tokens/s** |
| Step time | median 0.087 s; slowest after warm-up 0.091 s; first step 2.2 s (one-time kernel load) |
| Peak GPU memory | 2.19 GB |
| Wall time | 19.7 s |
| Loss | finite throughout |
| TDR or driver reset | **none** |

The GPU health check ran before the job, after the install and after the probe. It looks at System-log events 41,
6008 and 4101 in the last 2 hours, and at the count of `LiveKernelReports\WATCHDOG` dumps. All three checks were
clean: no events and no new dumps.

The WSL lane was not probed. Native Windows works, and the WSL lane is memory-capped by default.

## Safety rules (owner-approved, 2026-11-28)

1. **The TDR delay stays at the Windows default (2 s).** No registry change and no reboot. Raising it needs a new
   owner decision.
2. **Keep kernels small.** Use micro-batches, and keep sequences and widths modest, so every kernel is far below
   2 s. The probe's steady step, which is many kernels together, is ~0.09 s.
3. **Watchdog.** Before and after every GPU job, check the event log and the WATCHDOG dump count. Abort a job when
   a step takes more than 1 s after warm-up.
4. **On the first TDR, driver reset or sign of memory pressure: stop.** Record it, and never make another GPU call
   until the owner decides. A follow-up GPU call after a hang once rebooted this class of machine.
5. One GPU job at a time, with the host's GPU claimed for the duration.
6. Consent covers H1 and the S13 smoke run (at most 1 hour of GPU work). Anything larger needs a new consent.

## What this means for the budget

At about 47k tokens/s for a 20M-parameter model, a ~10M-parameter smoke model processes tens of millions of
tokens in minutes. A 150M pass-1 model should run at roughly 4–7k tokens/s (scaling by parameters), so 3B
tokens takes about 5–8 days. That is slower than the plan's 2.5-day estimate, and S13 measures the real figure.
