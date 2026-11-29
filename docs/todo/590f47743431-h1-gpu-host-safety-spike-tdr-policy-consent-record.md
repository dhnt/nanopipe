---
id: 590f47743431
kind: spike
title: 'H1: GPU host safety spike: TDR policy, consent record, bounded ROCm probe'
seq: 2
status: done
priority: p1
labels:
    - nanopipe
created: 2026-11-29T04:21:38.719087Z
assignee: claude-opus5.5
sprint: 750
sprint_id: f4ffc26c-98a7-5e48-b7dc-5f8e06198782
sprint_title: 'nanopipe: small frontier-shaped LLM pipeline in Bash#'
closed: 2026-11-29T08:13:49.449265Z
closed_by: claude-opus5.5
---

Phase 0. Depends on: none. Venue: the Strix Halo class GPU host (native Windows PyTorch-ROCm first, WSL second). Claim the host before any step; release after.
Background: a long GPU job on this class of host previously hung the iGPU (Windows TDR, default 2 s) and rebooted the machine. Nothing in this repo may run a training job there before this story is accepted.
Scope:
1) Write a TDR and abort plan (TdrDelay/TdrLevel proposal, per-step kernel size limits, watchdog, never retry after a TDR) and get the owner's explicit approval before changing any setting.
2) A consent record: what will run on the host (effects: read, write, exec, net for downloads; GPU), for how long, and the abort rules. The owner says yes in writing on this story.
3) A bounded probe: a ~10M-parameter model, 200 steps, seq 512, on native Windows ROCm and (if safe) WSL. Record torch/ROCm versions, device, tokens/s, peak memory, wall time, and whether any TDR or driver reset occurred.
Acceptance: approved TDR plan and consent recorded on the story; probe numbers for each lane; a short how-to (docs/gpu-host.md) with the exact working setup (PyTorch-ROCm wheel source, device flags, SDPA, no fp8, gloo); zero TDRs. If a TDR happens: stop, record it, do not retry.

Common rules:
- Plan: docs/plan.md. Start from current origin/main; rebase before submitting.
- Commit trailers: Sprint: #750, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>.
- Fenced third-party code keeps an origin header (repository, commit, licence); update NOTICE / THIRD_PARTY.md in the same commit. Permissive licences only (MIT, BSD, Apache-2.0).
- No long training or heavy runs on a laptop or dev machine. GPU work only on the claimed GPU host, and only after H1 is accepted. Fast unit checks per story; long runs only in S13 and SH1.
- Public repo: no host names, addresses, home paths, personal names or credentials in code, docs or logs.
- bashy shapeware / software-shaping issues: if a bug or missing feature in bashy (dag, Bash#, conform, shapeware runbooks, sprint/todo, oci sandbox) BLOCKS this story, or a missing feature would CLEARLY SPEED IT UP, stop and tell the conductor (exact command, venue, expected vs actual, what it blocks or how much time it would save) and wait for the owner's decision. Minor issues: note them on this story and continue. Do not work around a bashy defect inside this repo without a recorded decision.

## Owner decisions (2026-11-28, recorded by the conductor)

- **TDR plan (approved):** keep the Windows TDR delay at its default (2 s); no registry change and no reboot. Every GPU kernel is kept far below 2 s: micro-batches, sequence length at most 512 in the probe, small models. A watchdog checks the driver and the system event log before and after each GPU job. **Stop on the first TDR, driver reset or memory-pressure sign, and never retry a GPU call after one.** Raising the TDR delay needs a new owner decision.
- **Consent (given as described):** native Windows first. Covers uv-managed Python 3.12 plus AMD ROCm torch wheels (~3 GB) in a user cache directory; small dataset downloads for the smoke profile (a few GB); this probe (~15 min); and the S13 smoke run (all 13 stages, at most 1 hour, GPU). Effects: read, write, exec, net. No WSL, podman or WSL-memory configuration changes. Scope: H1 and S13 only.
