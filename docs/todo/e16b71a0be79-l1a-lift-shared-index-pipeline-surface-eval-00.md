---
id: e16b71a0be79
kind: doc
title: 'L1a: Lift: shared index + pipeline surface + eval (00)'
seq: 19
status: done
priority: p1
labels:
    - nanopipe
    - shapeware
created: 2026-11-29T10:51:51.288563Z
assignee: claude-fable5.2
sprint: 750
sprint_id: f4ffc26c-98a7-5e48-b7dc-5f8e06198782
sprint_title: 'nanopipe: small frontier-shaped LLM pipeline in Bash#'
closed: 2026-11-29T11:26:48.159603Z
closed_by: claude-opus5.5
---

Surfaces: shapeware/pipeline (the dag chain and the nanopipe CLI: stages, run, status, fixture, the refusal and order rules) and shapeware/eval. Also create shapeware/index.bsh (copied verbatim from bashy: `bashy kb show shapeware-lift-app` says where it comes from) and shapeware/apps (one line per surface, all 14).
Part of L1 (6fec7166, phase 2: lift into shapeware). Phase 1 code is on main and every stage runs end to end on CPU with the tiny profile (tests/test_chain.py). The GPU smoke run (S13) is still finishing on the GPU host; do not wait for it.

How to lift (runbooks that ship with bashy):
- `bashy kb show shapeware-lift-app` (the procedure) and `bashy kb show shapeware-spec-from-app` (how to write the spec). Follow the steps for your surfaces only.
- A surface folder `shapeware/<stage>/` holds SKILL.md, CONTRACT.md, features.yaml, examples/, dag.md (lifecycle: source, build, test, install, run; serve/stop where the stage has them; every step with `Effects:` and `Band: unmeasured`) and contract.bsh (effect cap).
- Contracts come from REAL runs on the **tiny** profile (CPU, seconds): `./nanopipe fixture --profile tiny`, then the stage, or the chain as in tests/test_chain.py. They check structure, not model quality: exit codes; refusal (exit 2) without the input; metrics.json key set and the stage-specific metric keys present; outputs written (checkpoint files, DONE, side files); stage order enforced. Metric VALUES are open values.
- Work on the CPU only. No GPU, no smoke profile, no large downloads.

Acceptance:
- `conform spec check` clean for each of your surfaces (`bashy conform spec check shapeware/<stage>`).
- `bashy conform cert` passes 3 runs with no noisy assertion, and `bashy conform mutate` kills every mutant, each on the tiny profile on this machine (keep mutate bounded: if it would exceed about 15 minutes, shard it or report the size instead of letting it run).
- Each SKILL.md lists its Open questions for the owner review (L1 parent).
- Report: commits, per-surface cert/mutate numbers, open questions, and any bashy shapeware/conform defect (stop and tell the conductor if one blocks you or a missing feature would clearly speed you up).

Ownership: only your `shapeware/<stage>/` folders (L1a also owns shapeware/index.bsh and shapeware/apps). Do not change stage code; a contract that cannot pass because of a code defect is reported as a known issue or a finding, not fixed here.

Common rules: start from origin/main; commit trailers Sprint: #750, Story: #<seq>, Story-ID: <id>, Agent: <your agent name>; public repo: no host names, addresses, home paths, personal names or credentials.
