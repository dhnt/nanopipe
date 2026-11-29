# Stage 05a-trajectories: teacher trajectories

The stage lets a teacher model work on the **training split** of the domain tasks, one shell command
per turn. Every command runs in a sandbox, the task's verifier labels the episode pass or fail, and the
stage writes an SFT set, preference pairs and a dataset card.

```bash
./nanopipe fixture --profile tiny                          # tokenizer input for the tiny profile
bashy --bashsharp stages/05a-trajectories.bsh --profile tiny
```

Output, under `$NANOPIPE_HOME/runs/<profile>/05a-trajectories/`:

| File | Content |
|---|---|
| `trajectories.jsonl` | every episode: `messages`, executed `steps` (command, exit code, output), `passed`, `n_tokens` |
| `sft.jsonl` | passing episodes: `system` plus alternating user/assistant `messages` (nanochat chat format) |
| `pairs.jsonl` | `chosen` (pass) over `rejected` (fail) on the same task; `kind`, `label_source: verifier` |
| `dataset_card.md`, `card.json` | teacher model, revision, licence, sandbox, splits, counts |
| `metrics.json`, `log.txt`, `DONE` | the shared stage contract |

It is a side stage: it produces data, not a checkpoint, so it is not in `stages/stages.yaml`. Its inputs
are the profile's tokenizer (to count tokens the way SFT will render them) and a task manifest. It exits
with status 2 when either is missing.

## Tasks (`tasks.jsonl`)

One JSON object per line:

| Key | Meaning |
|---|---|
| `id`, `domain` | unique id; `bash`, `bashsharp` or `todo` |
| `split` | `train` or `heldout`. Only `train` tasks are ever run |
| `prompt` | what the model is asked to do |
| `setup` | shell run in the sandbox before the episode |
| `verify` | shell run after the episode; exit 0 means pass |
| `reference` | a known-good command list (optional; the fake teacher replays it) |
| `needs` | tools the sandbox must have (`bashy`, `bashy-todo`); tasks are skipped, and counted, when one is missing |

`tasks.jsonl` here is a small seed set of training tasks written for this stage. Point `TRAJ_TASKS` at
the training split of the stage-00 domain suites to use those instead, and `TRAJ_HELDOUT` at their
held-out manifest (ids, `sha256` prompt hashes or prompts). A task is dropped when its split is not
`train`, or when its id or normalised prompt hash matches a held-out entry; the stage re-checks its
output against the held-out set before writing anything.

## Settings

`TRAJ_*` keys in `profiles/<name>.env`; an environment variable of the same name overrides the profile.
Defaults are in `src/nanopipe/stages/trajectories.py`.

| Key | Default | Meaning |
|---|---|---|
| `TRAJ_TEACHER` | `qwen3-coder-30b-a3b-instruct` | a teacher cleared in `THIRD_PARTY.md` section 3 (`gpt-oss-20b` is the other), or `fake` |
| `TRAJ_TEACHER_URL` | `http://127.0.0.1:8080/v1` | OpenAI-compatible endpoint. Loopback only, unless `TRAJ_TEACHER_ALLOW_NONLOCAL=1` |
| `TRAJ_TEACHER_SERVED_MODEL` | the teacher id | model name sent in the request |
| `TRAJ_SANDBOX` | `oci` | `oci`, or `local` (unsafe; accepted only with the fake teacher) |
| `TRAJ_OCI_IMAGE` | none | image for the `oci` runner |
| `TRAJ_TASKS`, `TRAJ_HELDOUT` | `data/trajectories/tasks.jsonl`, none | manifests |
| `TRAJ_DOMAINS`, `TRAJ_MAX_TASKS`, `TRAJ_SAMPLES` | all, all, 2 | selection and samples per task |
| `TRAJ_MAX_TURNS`, `TRAJ_CMD_TIMEOUT` | 6, 30 s | episode limits |
| `TRAJ_TEMPERATURE`, `TRAJ_MAX_NEW_TOKENS` | 0.8, 512 | sampling |

`TRAJ_TEACHER_API_KEY` (environment only) is sent as a bearer token if the local server asks for one.

## Serving the teacher (GPU host only)

Do not download or run the teacher on a development machine. On the GPU host, with llama.cpp at the
commit pinned in `NOTICE`:

```bash
hf download Qwen/Qwen3-Coder-30B-A3B-Instruct --revision b2cff646eb4bb1d68355c01b18ae02e7cf42d120 --local-dir teacher
python convert_hf_to_gguf.py teacher --outfile teacher-f16.gguf
llama-quantize teacher-f16.gguf teacher-q4_k_m.gguf Q4_K_M
llama-server -m teacher-q4_k_m.gguf --alias qwen3-coder-30b-a3b-instruct --host 127.0.0.1 --port 8080 --jinja -c 8192 -ngl 99
```

Converting the pinned revision yourself keeps the model's origin exact. ollama also serves an
OpenAI-compatible endpoint (`http://127.0.0.1:11434/v1`); if you use it, check that the tag you pull is
built from the cleared model and set `TRAJ_TEACHER_SERVED_MODEL` to that tag. The dataset card records
the cleared model, its revision and licence, the served name, and the model list the server reports.

## Sandbox

- `oci`: each command runs in a fresh container, `bashy oci run --rm --network=none --cap-drop=all
  --security-opt=no-new-privileges`, with memory, process and time limits. Only the episode's own
  directory is mounted (work directory and a throwaway HOME). Before any episode the stage starts one
  container and refuses to continue unless the loopback interface is the only network interface.
- `local`: runs commands on the host in a temp directory with a temp HOME. It is **not** a sandbox. It
  exists so the tests can run without a container engine, and the stage refuses to use it with a real model.

`Containerfile` builds the image: a slim Debian base plus a Linux `bashy` binary.
