# Stage 09 inputs and evidence

The stage consumes the checkpoint from the `input_stage` in `stages/stages.yaml`
(currently DPO). Tiny uses the real fixture model with a constrained two-token
policy (`0` or `1`). The three authored tasks exercise Python assertions,
Bash# check **and execution**, and GSM8K-style `####` answer extraction. This is
an optimizer/integration test, not a model-quality benchmark or GSM8K dataset.

For smoke, place `rlvr_tasks.json` and disjoint `rlvr_eval_tasks.json` in the input
run directory. Both are JSON arrays. Each record has `domain` (`code`, `bashsharp`,
`gsm8k`), `prompt`, optional `prefix` (prepended to the generated completion), and
`tests` (executable assertions appended to code), or `answer` (`#### 42`) for math.
Use licence-cleared GSM8K training/test examples and trusted domain tests in S13.
The policy generates unrestricted tokens on smoke; no candidate answers are supplied.
Prompts whose observed rollout pass rate is outside inclusive [0.1, 0.8] are
resampled, with a finite attempt budget. Exhaustion fails without DONE rather
than silently reporting a successful no-op training run.

Set `RLVR_SANDBOX_IMAGE` to an image pinned with `@sha256:` containing `python`
and `bashy`. Podman must already work on the GPU host. Containers run without
network, with a read-only root and input mount, dropped capabilities, non-root
user, memory/PID/CPU limits and a ten-second deadline. Containers are removed on
completion or timeout. Image availability and verifier capability need S13
preflight; the tiny gate does not download or build images. Generated execution
never falls back to the host. Tiny only executes the authored `0`/`1` programs.

`profiles/smoke.env` bounds training at 20 updates, groups of 8, 128 new tokens,
24 resampling attempts per update, two optimizer epochs, learning rate 0.0001,
clip-low 0.2 and clip-high 0.28. Expected GPU runtime is roughly 2–5 minutes for
a small prompt set with few rejected groups, unmeasured; pathological filtering
can take substantially longer before the finite budget fails. No GPU run was
performed for this story. Full-prefix decoding is portable but not KV-cached.

Artifacts are a nanochat checkpoint, numeric `metrics.json`, and
`reward_curve.json` (per-update reward/loss). Domain pass-rate deltas use the same
sampling seed before and after on evaluation tasks. Tiny reuses its three toy
tasks and labels `constrained_policy=1`; its deltas are not held-out improvement.
The algorithm is an original implementation following nanochat chat_rl's
mean-centered group advantages and token normalization, extended with frozen
old-policy log-probabilities, asymmetric PPO clipping and dynamic sampling.
No third-party source is copied into this stage.

## smoke.json

Five authored tasks for the GPU-host smoke run (three GSM8K-style answers, two Bash# completions with executable checks). A stand-in until a task builder exists (a pass-1 gap). Python-code tasks need a sandbox image with Python, which the smoke image does not have.
