# Offline operation

Export `NANOPIPE_OFFLINE=1` before starting Nanopipe. Missing remote resources
raise a named error and the CLI exits 2. Local teacher, judge and console
loopback traffic remains available. This switch governs Nanopipe, not a
firewall or commands issued separately by the operator. Run standalone uv
commands with `uv sync --offline --frozen` and a populated cache.

## Resource inventory

Python paths below are relative to `src/nanopipe/`. Locations identify the
guard or the network operation. Prepare resources on a connected machine
before moving the bundle to the destination.

| Location | Online resource | Offline replacement |
| --- | --- | --- |
| source.py:53,63,94 | nanochat clone, checkout and cleared code fetches | Pinned local third_party checkouts |
| hf.py:74,91,111,139 | Hub licence metadata and snapshot | Licensed local model mirror |
| data/sources.py:70,90 | Hub train splits, Stack v2 S3 blobs | Prehydrated rows with content, local shards or tiny fixtures |
| eval/general.py:50, stages/eval.py:80 | Benchmark fallback download | Pinned test parquet under NANOPIPE_HOME/eval/hub or tiny samples |
| __init__.py:17, third_party/nanochat/nanochat/flash_attention.py:33 | Optional CUDA kernel lookup | Hub offline cache or torch SDPA |
| offline.py:26, adapters/teacher.bsh:11, adapters/judge.bsh:11 | Teacher and judge HTTP, redirects, proxies | Loopback server with local weights, no redirects or environment proxies |
| offline.py:41, adapters/sandbox.bsh:58 | Implicit image pulls for evaluation, trajectories, agent RL and RLVR | Load the saved image into a local engine. Inspect before use and run with --pull=never |
| tools/cloud/pass1.bsh:71,87,211-219 | AWS controls, S3 artifacts, bashy binary | Local training and local artifacts |
| tools/cloud/pass1.bsh:746-755,777,808-812 | apt, uv sync, CUDA wheels, llama.cpp, GGUF or Hub teacher conversion | Installed runtime, locked cache and local GGUF |
| tools/cloud/pass1.bsh:855, tools/cloud/sandbox.Containerfile:4 | OCI build base image | Saved sandbox image |
| tools/gpu-host/smoke-setup.bsh:17-45, probe-run.ps1:1 | Git, Python, ROCm wheels, llama.cpp, GGUF, bashy | Preprovisioned GPU host |
| tools/gpu-host/smoke-run.bsh:67, data/trajectories/Containerfile:7 | GPU smoke image build and registry base | Loaded sandbox image |

Cloud and GPU bootstrap scripts require remote provisioning, so offline mode
rejects the script before it creates any resources. Use local pipeline commands
for training. Standalone Shapeware DAGs use the containing checkout or a local
mirror and an offline uv cache. Locations below are in each surface's
`shapeware/<surface>/dag.md`.

| Surface | Git source | uv package access |
| --- | --- | --- |
| agent-rl, dpo, rlvr, rm | 21,27 | 50-51 (already offline) |
| decide, longctx, midtrain, sft, trajectories | 24 | 37 (already offline) |
| distill, release | 15 | 24 |
| eval, pipeline | 27 | 44 |
| data, pretrain, tokenizer | nanopipe source (17) | 28,39 |

## External models

The decide stage accepts `INIT_FROM=hf:<org>/<repo>@<40-hex-commit>` or
`INIT_FROM=local:/path/to/snapshot`. Other stages must explicitly declare
`accepts_external_init` before accepting either form. Install the locked
`hf` extra when preparing this environment.

The pinned form first checks `$NANOPIPE_HOME/models/<org>/<repo>/<commit>`,
then `$NANOPIPE_MODEL_MIRROR/<org>/<repo>/<commit>` when configured. Only
online mode may fetch a missing snapshot. A malformed local record always
stops resolution. The local form reads only the specified directory.

Use a Transformers snapshot with weights, tokenizer, configuration and
`init_from.json` from the original licensed fetch. The record must contain
`repo`, `revision` and `licence` strings. All licences must be on the existing
permissive allowlist. The stage keeps the full record alongside its metrics.
