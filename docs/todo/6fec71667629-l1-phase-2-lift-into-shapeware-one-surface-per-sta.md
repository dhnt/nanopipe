---
id: 6fec71667629
kind: doc
title: 'L1: Phase 2: lift into shapeware, one surface per stage plus pipeline'
seq: 17
status: done
priority: p1
labels:
    - nanopipe
created: 2026-11-29T04:21:47.436844Z
assignee: claude-opus5.5
sprint: 750
sprint_id: f4ffc26c-98a7-5e48-b7dc-5f8e06198782
sprint_title: 'nanopipe: small frontier-shaped LLM pipeline in Bash#'
closed: 2026-11-29T15:10:09.054237Z
closed_by: claude-opus5.5
---

Phase 2. Depends on: S13.
Scope: follow the runbooks that ship with bashy (`bashy kb show shapeware-lift-app`, `shapeware-spec-from-app`): shapeware/index.bsh copied verbatim from bashy, shapeware/apps, one surface folder per stage (shapeware/<stage>/) plus shapeware/pipeline. Each surface: SKILL.md, CONTRACT.md, features.yaml, examples/, dag.md lifecycle (source, build, test, install, run; serve/stop where needed; every step with Effects: and Band: unmeasured), contract.bsh effect cap. Contracts come from real smoke runs and check structure: exit codes, JSON keys, outputs written, stage order enforced; metric values are open values.
Acceptance: `bashy --bashsharp shapeware/index.bsh check` clean; `coverage` reports every app COVERED; owner review of each spec recorded (open questions settled); every surface certified on the venue: `bashy conform cert` 3 runs with no noisy assertion and `bashy conform mutate` with every mutant killed. Spec author is a different agent from the phase-1 builders.

Common rules:
- Plan: docs/plan.md. Start from current origin/main; rebase before submitting.
- Commit trailers: Sprint: #750, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>.
- Fenced third-party code keeps an origin header (repository, commit, licence); update NOTICE / THIRD_PARTY.md in the same commit. Permissive licences only (MIT, BSD, Apache-2.0).
- No long training or heavy runs on a laptop or dev machine. GPU work only on the claimed GPU host, and only after H1 is accepted. Fast unit checks per story; long runs only in S13 and SH1.
- Public repo: no host names, addresses, home paths, personal names or credentials in code, docs or logs.
- bashy shapeware / software-shaping issues: if a bug or missing feature in bashy (dag, Bash#, conform, shapeware runbooks, sprint/todo, oci sandbox) BLOCKS this story, or a missing feature would CLEARLY SPEED IT UP, stop and tell the conductor (exact command, venue, expected vs actual, what it blocks or how much time it would save) and wait for the owner's decision. Minor issues: note them on this story and continue. Do not work around a bashy defect inside this repo without a recorded decision.

## Owner review recorded (2026-11-29)

Gate 1 passed: all 58 open questions accepted as specced, SH1 approved (form nanopipe-owner-review). Children L1a-L1e accepted with cert x3 and mutate (all mutants killed) reproduced by the conductor; index.bsh check clean; coverage all COVERED.
