# Follow-up plan: agent skills — collect, convert to Bash#, select, and train small models on them

Status: backlog, planning only (filed 2026-11-29). Nothing here runs before the owner reviews it.

## Descoped 2026-11-30 (owner)

The conversion and training parts are dropped. Conversion may use the open teacher only, premium-model output
is never training data, and the open teacher's conversions are not a sound training set today. The sprint now
does this instead: collect public skills (K0, K1) and use them as the test set for the skill support bashy
already ships (`bashy skill add`, `verify`, `show`, `export`, `run`), so the gaps are counted and filed as
bashy stories (K6). Nothing is converted by a model and nothing is trained.

| ID | State after the descope |
|---|---|
| K0 | Kept |
| K1 | Kept; a sample of a few hundred skills is enough |
| K2 | Won't do |
| K3 | Kept, optional, last; needs no conversion (depends on K1 and Sprint 759 D2) |
| K4 | Unchanged; delivered in Sprint 759 |
| K5 | Won't do |
| K6 | New: admission survey and gap list; fixes land in bashy |

The sections below are the original plan, kept for the record. Where they describe conversion, the converter
model or training on pairs, they no longer apply.

## Goal

Agents need the right skill for a task, in a form that runs here. Thousands of agent skills are published on
GitHub (a SKILL.md with instructions, often with scripts). This plan builds, with nanopipe's stages:

1. a **corpus** of permissively licensed skills, each converted into a Bash# skill-script and **checked by
   programs**, not by a model's opinion;
2. a small **skill selector**: given a task and the top candidates from a cheap search, pick one with a
   calibrated probability, or abstain;
3. a small **converter model** that writes and adapts Bash# skill-scripts, post-trained on the checked
   conversions.

The selector and the converter are the parts a host can keep improving later, from its own outcomes. That
host-local loop is outside this repo; this repo provides the pipeline it runs.

## Owner decisions (2026-11-29)

- **Conversion uses the open teacher only** (the R0-cleared Qwen3-Coder, Apache-2.0, served locally). Outputs
  of premium vendor models are never used as training data. Their terms restrict training other models on
  their outputs.
- Sources are permissive only: MIT, Apache-2.0, BSD, per file. No licence means excluded.

## How it fits nanopipe

- **Collect** is a data job, using the data stage's tools: dedupe (MinHash), a provenance manifest, and
  decontamination against the held-out sets.
- **Convert** is a trajectories-style job. The teacher proposes a conversion. The sandbox (no network)
  checks it, and a conversion is accepted only when all three pass:
  - `bashy --bashsharp --check` passes;
  - the conversion gives the same results as the original on the same generated inputs;
  - the skill's own tests pass, where it has any.

  Rejections keep their reason. The accepted pairs (original, Bash#) are the training set. The same checks
  are a reward a program computes, which is what RLVR and agent RL train on.
- **Select** is a choice question, exactly what the typed-decision stage (Sprint 759, `06b-decide`)
  answers: a task description plus about 20 candidate skill descriptions from a keyword or embedding search.
  Labels come from synthetic tasks the teacher writes per skill, with similar skills as hard negatives. The
  JEPA objective (Sprint 758) fits too: a task description and the skill that does it are a paired view.
- **Train the converter**: SFT on the accepted pairs, then RLVR with the checkers as the reward.
  - Writing code needs a base model of 1.5B or more, such as Qwen2.5-Coder-1.5B or Qwen3-1.7B (both
    Apache-2.0).
  - nanopipe's `INIT_FROM` loads only its own checkpoints today, so one story adds external base models.
    Sprint 759's `DECIDE_BACKBONE` control needs the same.

## Safety

- Collected skills are other people's code. Nothing collected runs outside the no-network sandbox: not the
  original, not a conversion.
- Skill text is data, never instructions. The teacher's prompt frames it as such. A conversion that adds
  network access, credentials handling or file access beyond what the original had is rejected.
- Provenance (repo, commit, path, licence) travels with every row. A takedown removes its rows and anything
  trained after them is marked.

## Stories

| ID | Title | Depends on | Acceptance (summary) |
|---|---|---|---|
| K0 | Licence, safety and source record | - | Source list and search queries; per-file licence filter (MIT, Apache-2.0, BSD; none = excluded); the excluded list with reasons; prompt-injection handling; the sandbox-only rule; the takedown procedure |
| K1 | Skill collector | K0 | A Bash# job that finds skill folders on GitHub through the API, keeps permissive files, dedupes, and writes `skills.jsonl` (id, repo, commit, path, licence, SKILL.md, scripts) with counts per licence and per source; it never runs collected code; tiny committed sample |
| K2 | Conversion with the open teacher and the checkers | K1; umbrella Sprint 763 S1 and S2 for conversions with typed expressions | Teacher-proposed Bash# skill-scripts checked by `--check`, sandbox parity on generated inputs and the skill's own tests; `pairs.jsonl` of accepted conversions plus rejection reasons; acceptance rate per source type (shell, Python, other); each accepted conversion declares a typed signature; a prose-only skill has no parity check and is counted separately |
| K3 | Skill selection data and selector | K1, Sprint 759 D2 | Synthetic tasks per skill with hard negatives; a held-out split by repo; the decide stage trained as a skill selector over the top 20 from a keyword search; top-1 accuracy, ECE, abstain rate, latency on CPU |
| K4 | External base models for INIT_FROM | - | `INIT_FROM` accepts a permissive Hugging Face base (pinned revision, licence recorded) for SFT, RLVR and decide; tiny test with a tiny model; delivered in Sprint 759 (moved 2026-11-30), consumed here |
| K5 | Small converter model and report | K2, K4, umbrella Sprint 763 S1 and S2 | SFT on the accepted pairs, then RLVR with the checkers as the reward, on a 1.5B or larger base; pass rate on held-out skills against the teacher; docs/report-skills.md. Venue and any spend: owner decision at the time |

Rescoped 2026-11-30 with umbrella Sprint 764 (the agentic constructs; umbrella `docs/agentic-constructs.md`): K2
gained the typed signature and the rule for prose-only skills; K3 depends on K1, not K2, because the selector
needs descriptions and not conversions; K2 with typed expressions and K5 wait on umbrella Sprint 763, because
`bashy --bashsharp --check` passes scripts with type errors today. K0, K1 and K3 can start without it.

Not in MVP: skills from sources other than GitHub, non-English skills, a public release of the corpus or the
models, and the host-local improvement loop (outside this repo).
