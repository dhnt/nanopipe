---
id: 48e0992e7f5d
kind: feature
title: 'S6: Teacher serving and sandboxed trajectory generator'
seq: 9
status: done
priority: p2
labels:
    - nanopipe
created: 2026-11-29T04:21:42.697279Z
assignee: claude-fable5.2
sprint: 750
sprint_id: f4ffc26c-98a7-5e48-b7dc-5f8e06198782
sprint_title: 'nanopipe: small frontier-shaped LLM pipeline in Bash#'
closed: 2026-11-29T05:32:51.43413Z
closed_by: claude-opus5.5
---

Phase 1. Depends on: R0, S2.
Scope: serve an R0-cleared open-weight teacher locally (llama.cpp or ollama). Generate trajectories for the training split of the S2 domain tasks: the teacher acts, every command runs in a network-less container sandbox (`bashy oci`), a verifier labels pass/fail. Output: SFT trajectories, preference pairs (pass vs fail, teacher vs student later), and a dataset card.
Acceptance: a smoke-sized trajectory set with pass/fail labels; no network inside the sandbox; no task from the held-out split used; dataset card with teacher model, version and licence.
Build against the shared interface contract (docs/plan.md section 5a): develop and test with `nanopipe fixture --profile tiny` on CPU; do not wait for earlier stages to be finished; the conductor integrates in S13. Deliver a tiny-profile test for this stage.

Common rules:
- Plan: docs/plan.md. Start from current origin/main; rebase before submitting.
- Commit trailers: Sprint: #750, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>.
- Fenced third-party code keeps an origin header (repository, commit, licence); update NOTICE / THIRD_PARTY.md in the same commit. Permissive licences only (MIT, BSD, Apache-2.0).
- No long training or heavy runs on a laptop or dev machine. GPU work only on the claimed GPU host, and only after H1 is accepted. Fast unit checks per story; long runs only in S13 and SH1.
- Public repo: no host names, addresses, home paths, personal names or credentials in code, docs or logs.
- bashy shapeware / software-shaping issues: if a bug or missing feature in bashy (dag, Bash#, conform, shapeware runbooks, sprint/todo, oci sandbox) BLOCKS this story, or a missing feature would CLEARLY SPEED IT UP, stop and tell the conductor (exact command, venue, expected vs actual, what it blocks or how much time it would save) and wait for the owner's decision. Minor issues: note them on this story and continue. Do not work around a bashy defect inside this repo without a recorded decision.

Teacher: put the teacher behind a small client interface (an OpenAI-compatible HTTP endpoint, as served by llama.cpp or ollama) with a deterministic fake teacher for tests. Do not download or run the 20-30B teacher on this machine. Sandbox: a runner interface with two backends: `oci` (`bashy oci run` with no network and a throwaway HOME) and `local` (temp dir and temp HOME, for tests only, marked unsafe). Test with `local` and the fake teacher.


## Wave-2 dispatch rules (conductor, 2026-11-28)

Eleven stages are being built at the same time, so keep to your own files:
- **You own:** `stages/NN-<your stage>.bsh`, a new module `src/nanopipe/stages/<your_stage>.py` (plus helpers under `src/nanopipe/<your_stage>/` if needed), `tests/test_<your_stage>.py`, and any data files under `data/<your_stage>/`.
- **Shared files** (`src/nanopipe/core.py`, `stages/stages.yaml`, `stages/common.bsh`, `pyproject.toml`, `uv.lock`, `dag.md`, `README.md`, `docs/plan.md`): change them only additively and minimally (for example a new dependency, or a new profile key with a default), and list every shared-file change in your final report. Do not refactor shared code; propose it in your report instead.
- **Start from main at 77d592f or later:** `uv sync --extra cpu --extra test`, `./nanopipe source`, then build against `./nanopipe fixture --profile tiny` (real nanochat tokenizer and checkpoints). Your stage reads its input from the fixture or from the previous stage's run dir, never from a hard-coded path.
- **No heavy work on this machine:** no GPU, no multi-GB downloads, no model larger than about 1B parameters loaded. Tests use the `tiny` profile on CPU, in seconds, with downloads mocked or limited to a few MB from a cache. Real data volumes, the real teacher model and GPU runs belong to the `smoke` profile on the GPU host, which the conductor runs in S13. Make the smoke-profile settings explicit in `profiles/smoke.env` keys with comments.
- **Done means:** `uv run --no-sync python -m pytest -q -m "not slow"` passes, `bashy --bashsharp stages/NN-<stage>.bsh --profile tiny` succeeds against the fixture and writes metrics.json with real stage metrics in `metrics`, and the stage still refuses (exit 2) without its input.
- Report: commits (full SHAs), shared-file changes, the smoke-profile settings and expected runtime on the GPU host, and anything left for S13.


## Notes from the build (S6)

- **Stage placement.** The 13-stage table has no slot for this story, so it is a side stage,
  `stages/05a-trajectories.bsh`, writing to `runs/<profile>/05a-trajectories/`. It is not in
  `stages/stages.yaml` (every entry there with number >= 3 must carry a checkpoint). Inputs: the profile's
  tokenizer and a task manifest.
- **bashy, minor, not blocking: `bashy todo` under a fresh HOME.** On the development machine
  (`bashy --version`: `5.3.0(1)-bashy-dev (345f01d)`), `env -i PATH="$PATH" HOME=<empty dir> bashy todo list --json`
  in an empty directory does not answer: it creates `$HOME/.bashy/src` and `$HOME/go`, downloads a Go
  toolchain and modules (about 1 GB after 25 s) and was still running when stopped. Expected: an empty
  list at once, with no network use. `bashy --version` and `bashy --bashsharp --check` are immediate under
  the same HOME. Effect here: todo-domain tasks cannot run in the local test runner, so the `tiny` profile
  covers bash and Bash# only; the two todo seed tasks were checked by hand with the normal HOME. In the
  network-less container the same behaviour would make every todo task fail, so the stage probes
  `bashy todo` inside the sandbox and skips (and counts) todo tasks when the probe fails. Nothing was
  worked around.
- **bashy, minor: a `~~~py` fence does not see the caller's environment.** `TRAJ_X=1 bashy --bashsharp f.bsh`
  shows `TRAJ_X` in the shell part but not in `os.environ` inside the fence. The stage file passes the
  `TRAJ_*` variables to the fence as an argument, the same way the S1 stubs pass `NANOPIPE_HOME`.
- **Not run here:** the `oci` runner against a real container (this machine has no container VM) and a
  real teacher. Both are for the GPU host in S13; `tests/test_trajectories.py` has a `slow` test for the
  runner that needs `TRAJ_OCI_IMAGE`.
