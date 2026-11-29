---
id: fde52b1cc75a
kind: feature
title: 'S12: Stages 11-12: distill/merge, safety set, GGUF export, local serving'
seq: 15
status: done
priority: p2
labels:
    - nanopipe
created: 2026-11-29T04:21:46.143431Z
assignee: muse-wonder
sprint: 750
sprint_id: f4ffc26c-98a7-5e48-b7dc-5f8e06198782
sprint_title: 'nanopipe: small frontier-shaped LLM pipeline in Bash#'
closed: 2026-11-29T05:25:57.371768Z
closed_by: claude-opus5.5
---

Phase 1. Depends on: S11, S9.
Scope: stage 11 = sequence-level distillation or weight merging of the stage-09 and stage-10 checkpoints (record which wins). Stage 12 = a small refusal set (destructive commands, secrets) and dry-run-first behaviour in SFT data, GGUF export (llama.cpp convert, MIT), local serving, and `nanopipe chat` / `serve` / `stop`.
Acceptance: smoke profile runs; the GGUF loads and answers in llama.cpp or ollama; refusal-set pass rate recorded; `nanopipe serve` then `stop` works.
Build against the shared interface contract (docs/plan.md section 5a): develop and test with `nanopipe fixture --profile tiny` on CPU; do not wait for earlier stages to be finished; the conductor integrates in S13. Deliver a tiny-profile test for this stage.

Common rules:
- Plan: docs/plan.md. Start from current origin/main; rebase before submitting.
- Commit trailers: Sprint: #750, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>.
- Fenced third-party code keeps an origin header (repository, commit, licence); update NOTICE / THIRD_PARTY.md in the same commit. Permissive licences only (MIT, BSD, Apache-2.0).
- No long training or heavy runs on a laptop or dev machine. GPU work only on the claimed GPU host, and only after H1 is accepted. Fast unit checks per story; long runs only in S13 and SH1.
- Public repo: no host names, addresses, home paths, personal names or credentials in code, docs or logs.
- bashy shapeware / software-shaping issues: if a bug or missing feature in bashy (dag, Bash#, conform, shapeware runbooks, sprint/todo, oci sandbox) BLOCKS this story, or a missing feature would CLEARLY SPEED IT UP, stop and tell the conductor (exact command, venue, expected vs actual, what it blocks or how much time it would save) and wait for the owner's decision. Minor issues: note them on this story and continue. Do not work around a bashy defect inside this repo without a recorded decision.

GGUF: nanochat's architecture (ReLU², QK-norm, untied heads, and so on) may not map onto a llama.cpp architecture. First check whether a faithful conversion is possible. If it is not, export safetensors plus config, serve with nanopipe's own small HTTP server (`nanopipe serve` / `stop`, OpenAI-compatible chat endpoint), and record GGUF as a known gap with the reason. Do not fake a conversion.


## Wave-2 dispatch rules (conductor, 2026-11-28)

Eleven stages are being built at the same time, so keep to your own files:
- **You own:** `stages/NN-<your stage>.bsh`, a new module `src/nanopipe/stages/<your_stage>.py` (plus helpers under `src/nanopipe/<your_stage>/` if needed), `tests/test_<your_stage>.py`, and any data files under `data/<your_stage>/`.
- **Shared files** (`src/nanopipe/core.py`, `stages/stages.yaml`, `stages/common.bsh`, `pyproject.toml`, `uv.lock`, `dag.md`, `README.md`, `docs/plan.md`): change them only additively and minimally (for example a new dependency, or a new profile key with a default), and list every shared-file change in your final report. Do not refactor shared code; propose it in your report instead.
- **Start from main at 77d592f or later:** `uv sync --extra cpu --extra test`, `./nanopipe source`, then build against `./nanopipe fixture --profile tiny` (real nanochat tokenizer and checkpoints). Your stage reads its input from the fixture or from the previous stage's run dir, never from a hard-coded path.
- **No heavy work on this machine:** no GPU, no multi-GB downloads, no model larger than about 1B parameters loaded. Tests use the `tiny` profile on CPU, in seconds, with downloads mocked or limited to a few MB from a cache. Real data volumes, the real teacher model and GPU runs belong to the `smoke` profile on the GPU host, which the conductor runs in S13. Make the smoke-profile settings explicit in `profiles/smoke.env` keys with comments.
- **Done means:** `uv run --no-sync python -m pytest -q -m "not slow"` passes, `bashy --bashsharp stages/NN-<stage>.bsh --profile tiny` succeeds against the fixture and writes metrics.json with real stage metrics in `metrics`, and the stage still refuses (exit 2) without its input.
- Report: commits (full SHAs), shared-file changes, the smoke-profile settings and expected runtime on the GPU host, and anything left for S13.
