"""Stage 11: sequence-level distillation vs weight merging of stages 09/10.

Both candidates are built and scored on held-out fixture/data text:
  * merge: element-wise mean of the rlvr (09) and agent-rl (10) weights;
  * distill: student initialised from rlvr, trained briefly on sequences
    sampled from the agent-rl teacher (sequence-level only; the teacher and
    student share the in-repo tokenizer, plan section 8).
The lower held-out loss wins and is recorded in metrics. No third-party code
is copied here; nanochat is imported from the pinned source (MIT, see NOTICE).
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path

from nanopipe.core import controlled


def _held_out_texts(profile: str) -> list[str]:
    from nanopipe.core import FIXTURE_TEXT, data_dir
    import pyarrow.parquet as pq

    directory = data_dir(profile)
    shards = sorted(directory.glob("shard_*.parquet"))
    texts: list[str] = []
    for shard in shards:
        texts.extend(pq.read_table(shard).column("text").to_pylist())
    return texts[-8:] if texts else list(FIXTURE_TEXT[-8:])


def _train_texts(profile: str) -> list[str]:
    from nanopipe.core import FIXTURE_TEXT, data_dir
    import pyarrow.parquet as pq

    texts: list[str] = []
    for shard in sorted(data_dir(profile).glob("shard_*.parquet")):
        texts.extend(pq.read_table(shard).column("text").to_pylist())
    return texts[:-8] if len(texts) > 8 else (texts or list(FIXTURE_TEXT))


def eval_loss(model, tokenizer, texts, seq_len: int) -> float:
    import torch

    model.eval()
    losses = []
    with torch.no_grad():
        for text in texts:
            ids = tokenizer.encode(text)
            if len(ids) < 4:
                continue
            ids = ids[: seq_len + 1]
            x = torch.tensor([ids[:-1]], device=model.get_device())
            y = torch.tensor([ids[1:]], device=model.get_device())
            losses.append(float(model(x, targets=y)))
    if not losses:
        raise ValueError("no held-out text long enough to score")
    return sum(losses) / len(losses)


def merged_state_dict(state_a: dict, state_b: dict, alpha: float = 0.5) -> dict:
    import torch

    if set(state_a) != set(state_b):
        raise ValueError("checkpoints have different parameter keys; cannot merge")
    merged = {}
    for key in state_a:
        a, b = state_a[key], state_b[key]
        if a.shape != b.shape:
            raise ValueError(f"shape mismatch for {key}: cannot merge")
        if a.is_floating_point():
            merged[key] = (alpha * a.float() + (1 - alpha) * b.float()).to(a.dtype)
        else:
            merged[key] = a.clone()
    return merged


def _generate_teacher_sequences(teacher, tokenizer, texts, seq_len: int, count: int = 4, gen_len: int = 16):
    import torch

    teacher.eval()
    sequences = []
    for text in texts[:count]:
        prompt = tokenizer.encode(text)[:8]
        if len(prompt) < 2:
            continue
        ids = list(prompt)
        with torch.no_grad():
            for token in teacher.generate(prompt, max_tokens=gen_len, temperature=0.0):
                ids.append(token)
        sequences.append(ids[: seq_len + 1])
    return sequences


def distill_student(student, teacher, tokenizer, texts, seq_len: int, steps: int, seed: int):
    import torch

    from nanopipe.core import act, progress

    sequences = _generate_teacher_sequences(teacher, tokenizer, texts, seq_len)
    if not sequences:
        raise ValueError("teacher produced no sequences for distillation")
    # Freeze the untied lm_head so consolidation cannot drift the output head
    # away from the scored candidates on the tiny profile.
    for param in student.lm_head.parameters():
        param.requires_grad_(False)
    student.train()
    opt = torch.optim.AdamW((p for p in student.parameters() if p.requires_grad), lr=1e-3)
    generator = torch.Generator().manual_seed(seed)
    final_loss = 0.0
    for step in range(max(1, steps)):
        idx = int(torch.randint(len(sequences), (1,), generator=generator))
        ids = sequences[idx]
        x = torch.tensor([ids[:-1]], device=student.get_device())
        y = torch.tensor([ids[1:]], device=student.get_device())
        loss = student(x, targets=y)
        opt.zero_grad()
        loss.backward()
        opt.step()
        final_loss = float(loss.detach())
        control = progress(step + 1, max(1, steps), final_loss)
        act(control)  # no resume point: pause ends as stopped
    return {"distill_sequences": len(sequences), "distill_train_loss": final_loss}


@controlled
def run_distill(profile: str, seed: int | None = None) -> int:
    from nanopipe.core import UsageError, load_checkpoint, profile_values, save_checkpoint, stage_dir, stage_run
    from nanopipe.device import resolve_device

    try:
        values = profile_values(profile)
        seed = int(values["SEED"]) if seed is None else int(seed)
        for required in ("rlvr", "agent-rl"):
            done = stage_dir(required, profile) / "DONE"
            if not done.is_file():
                raise UsageError(f"distill: missing input DONE: {done}")
        device = str(resolve_device(values["DEVICE"]))
        seq_len = int(values["SEQ_LEN"])
        steps = int(values["STEPS"])
        alpha = float(values.get("DISTILL_ALPHA", "0.5"))
        input_path = stage_dir("agent-rl", profile)
        with stage_run("distill", profile, seed, input_path, device) as metrics:
            import torch

            torch.manual_seed(seed)
            model_a, tokenizer, meta_a = load_checkpoint("rlvr", profile, device)
            model_b, _, meta_b = load_checkpoint("agent-rl", profile, device)
            held_out = _held_out_texts(profile)
            train_texts = _train_texts(profile)

            merged_model = copy.deepcopy(model_a)
            merged_model.load_state_dict(merged_state_dict(model_a.state_dict(), model_b.state_dict(), alpha))
            merge_loss = eval_loss(merged_model, tokenizer, held_out, seq_len)

            student = copy.deepcopy(model_a)
            distill_info = distill_student(student, model_b, tokenizer, train_texts, seq_len, steps, seed)
            distill_loss = eval_loss(student, tokenizer, held_out, seq_len)

            if distill_loss < merge_loss:
                winner, winner_model, winner_loss = "distill", student, distill_loss
            else:
                winner, winner_model, winner_loss = "merge", merged_model, merge_loss
            save_checkpoint("distill", profile, winner_model, meta_b)
            metrics.update({
                "method_winning": winner,
                "merge_alpha": alpha,
                "merge_heldout_loss": merge_loss,
                "distill_heldout_loss": distill_loss,
                "winner_heldout_loss": winner_loss,
                "heldout_texts": len(held_out),
                **distill_info,
            })
        return 0
    except Exception as exc:  # stage contract: errors to stderr, exit 2
        __import__("nanopipe.core", fromlist=["report_error"]).report_error(exc)
        return 2


if __name__ == "__main__":
    raise SystemExit(run_distill(sys.argv[1] if len(sys.argv) > 1 else "tiny"))
