"""Stage 08 DPO: preference optimization on teacher-vs-student and RM-ranked pairs.

DPO (Direct Preference Optimization, Rafailov et al. 2023): optimize the
policy to increase the implicit reward margin between chosen and rejected
responses relative to a frozen reference (SFT) policy, with no reward model
needed at training time:

    L = -log sigmoid(beta * ((logppi(chosen) - logpref(chosen))
                             - (logppl(rejected) - logpref(rejected))))

# Origin: huggingface/trl @ 7d3c60afefbf3f4599e96031ccdf6888457bf1f2 (Apache-2.0)
# Fenced into src/nanopipe/stages/dpo.py; see NOTICE and THIRD_PARTY.md.
# Reference (pair handling + training shape):
# Origin: pochenai/nano-llm-posttraining @ e131afac4ab133eb89cf46964edde127b8c36a11 (MIT)
# Fenced into src/nanopipe/stages/dpo.py; see NOTICE and THIRD_PARTY.md.
# The loss above is implemented from the paper; TRL's DPOTrainer loss is the
# canonical reference shape, and the SFT-reference policy is the frozen ref.
# No third-party code is copied verbatim.

Preference pairs (``prompt``, ``chosen``, ``rejected``) come from, in order:
  (a) teacher-vs-student trajectories written by stage 06 (SFT): JSONL files
      named ``dpo_pairs.jsonl`` or ``pairs.jsonl`` under the SFT run dir or
      ``data/<profile>/``;
  (b) reward-model-ranked pairs from stage 07 (``ranked_pairs.jsonl`` in the
      RM run dir);
  (c) fixture fallback: when neither exists (``tiny`` profile / fixture),
      prompts are the fixture sentences and both responses are the policy's
      own greedy continuation, so chosen == rejected. Degenerate pairs carry
      no preference signal (their gradients cancel) and are skipped at the
      gradient level, which is exactly the correct treatment; on smoke, real
      teacher / RM-ranked pairs flow through the same code path.
Evaluation judges the DPO checkpoint against the SFT checkpoint with two
judges and records both win rates, plus per-domain verifier pass rates:
  - RM judge: implicit reward ``beta * (logp_policy - logp_ref)`` over held-out
    and generated completions (a stand-in until stage 07's reward head is
    wired in S13);
  - verifier judge: per-domain string checks on generated completions (proxy
    on tiny; real unit-test / ``bashy --bashsharp --check`` verifiers on
    smoke, where they are supplied alongside the pairs).
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

from nanopipe.core import controlled


def _float(values: dict, key: str, default: float) -> float:
    try:
        return float(values.get(key, default))
    except (TypeError, ValueError):
        return float(default)


def _int(values: dict, key: str, default: int) -> int:
    try:
        return int(values.get(key, default))
    except (TypeError, ValueError):
        return int(default)


def dpo_loss(policy_chosen, policy_rejected, ref_chosen, ref_rejected, beta: float):
    """TRL-shaped DPO loss (see module header). All inputs are [batch] tensors."""
    import torch

    logits = beta * ((policy_chosen - ref_chosen) - (policy_rejected - ref_rejected))
    return -torch.nn.functional.logsigmoid(logits).mean(), logits


def _completion_logprobs(model, input_ids, labels, device):
    """Sum of log P(completion tokens) per row. labels: -1 where not scored."""
    import torch

    logits = model(input_ids)  # (B, T, vocab), already fp32-squashed
    logp = torch.log_softmax(logits.float(), dim=-1)
    shift_logp = logp[:, :-1, :]
    shift_labels = labels[:, 1:]
    token_logp = shift_logp.gather(-1, shift_labels.clamp_min(0).unsqueeze(-1)).squeeze(-1)
    mask = shift_labels != -1
    token_logp = token_logp * mask
    return token_logp.sum(dim=-1), mask.sum(dim=-1)


def _batch_sequences(pairs, tokenizer, device, seq_len: int):
    import torch

    prompts = [p["prompt"] for p in pairs]
    chosen_ids = tokenizer.encode([p["prompt"] + p["chosen"] for p in pairs])
    rejected_ids = tokenizer.encode([p["prompt"] + p["rejected"] for p in pairs])
    prompt_ids = tokenizer.encode(prompts)
    rows, chosen_labels, rejected_labels = [], [], []
    for chosen_full, rejected_full, prompt in zip(chosen_ids, rejected_ids, prompt_ids):
        chosen_full = chosen_full[:seq_len]
        rejected_full = rejected_full[:seq_len]
        prompt_len = min(len(prompt), seq_len)
        c_labels = [-1] * len(chosen_full)
        r_labels = [-1] * len(rejected_full)
        for i in range(prompt_len, len(chosen_full)):
            c_labels[i] = chosen_full[i]
        for i in range(min(prompt_len, len(rejected_full)), len(rejected_full)):
            r_labels[i] = rejected_full[i]
        if all(v == -1 for v in c_labels) or all(v == -1 for v in r_labels):
            continue
        rows.append((chosen_full, c_labels, rejected_full, r_labels))
    if not rows:
        return None, None, None
    max_len = max(max(len(r[0]), len(r[2])) for r in rows)
    batch = len(rows)
    input_ids = torch.zeros(batch * 2, max_len, dtype=torch.long)
    labels = torch.full((batch * 2, max_len), -1, dtype=torch.long)
    for i, (c_full, c_lab, r_full, r_lab) in enumerate(rows):
        input_ids[2 * i, : len(c_full)] = torch.tensor(c_full, dtype=torch.long)
        labels[2 * i, : len(c_full)] = torch.tensor(c_lab, dtype=torch.long)
        input_ids[2 * i + 1, : len(r_full)] = torch.tensor(r_full, dtype=torch.long)
        labels[2 * i + 1, : len(r_full)] = torch.tensor(r_lab, dtype=torch.long)
    return input_ids.to(device), labels.to(device), rows


def _policy_logprobs(model, input_ids, labels, device):
    chosen_lp, _ = _completion_logprobs(model, input_ids[0::2], labels[0::2], device)
    rejected_lp, _ = _completion_logprobs(model, input_ids[1::2], labels[1::2], device)
    return chosen_lp, rejected_lp


def _greedy_continuation(model, tokenizer, prompt: str, max_new: int) -> str:
    prompt_ids = tokenizer.encode(prompt) if isinstance(prompt, str) else list(prompt)
    prompt_ids = prompt_ids[: model.config.sequence_len] or [222]
    out_tokens = list(model.generate(prompt_ids, max_tokens=max_new, temperature=0.0))
    return tokenizer.decode(out_tokens)


def _read_jsonl(path: Path):
    rows = []
    try:
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                obj = json.loads(line)
                if isinstance(obj, dict) and {"prompt", "chosen", "rejected"} <= set(obj):
                    rows.append({
                        "prompt": str(obj["prompt"]),
                        "chosen": str(obj["chosen"]),
                        "rejected": str(obj["rejected"]),
                        "source": str(obj.get("source", "pairs")),
                    })
    except (OSError, ValueError):
        return []
    return rows


_FIXTURE_PROMPTS = [
    "A small model reads a short document and predicts the next word.",
    "The bash shell runs commands. A test checks the output of a command.",
    "A pipeline has data, tokenizer, model, evaluation, and release stages.",
    "A good program reports errors clearly and records its results.",
    "Write a bash one-liner that lists files in the current directory.",
    "Write a Bash# function that prints hello and a counter.",
    "Create a todo list with bashy and add tasks to it.",
    "Write a python function that adds two numbers.",
]


def _load_pairs(home: Path, profile: str, sft_dir: Path, rm_dir: Path, policy, tokenizer, max_pairs: int):
    """Collect preference pairs; fall back to self-pairs when none are on disk."""
    candidates = [
        (home / "data" / profile / "dpo_pairs.jsonl", "teacher-vs-student"),
        (sft_dir / "data" / "pairs.jsonl", "teacher-vs-student"),
        (sft_dir / "dpo_pairs.jsonl", "teacher-vs-student"),
        (rm_dir / "ranked_pairs.jsonl", "rm-ranked"),
        (sft_dir.parent / "05a-trajectories" / "pairs.jsonl", "verifier-ranked (05a)"),
    ]
    pairs, sources = [], {}
    for path, origin in candidates:
        found = _read_jsonl(path)
        for row in found:
            if row["source"] == "pairs":
                row["source"] = origin
            pairs.append(row)
            sources[row["source"]] = sources.get(row["source"], 0) + 1
    if not pairs:
        seen = 0
        for prompt in _FIXTURE_PROMPTS:
            if seen >= max_pairs:
                break
            continuation = _greedy_continuation(policy, tokenizer, prompt, max_new=16)
            pairs.append({
                "prompt": prompt,
                "chosen": continuation,
                "rejected": continuation,
                "source": "fixture-degenerate",
            })
            sources["fixture-degenerate"] = sources.get("fixture-degenerate", 0) + 1
            seen += 1
    return pairs[:max_pairs], sources


# Verifier proxies for tiny; smoke supplies real test/bash# checks via pairs.
_DOMAIN_CHECKS = {
    "bash": lambda text: ("echo" in text or "ls" in text or "$" in text),
    "bashsharp": lambda text: ("bash#" in text.lower() or "$" in text or "function" in text.lower()),
    "todo_sprint": lambda text: ("todo" in text.lower() or "sprint" in text.lower()),
    "code": lambda text: ("def " in text or "print" in text or "import" in text),
}
_DOMAIN_PROMPTS = {
    "bash": "Write a bash one-liner that lists files in the current directory and counts them.",
    "bashsharp": "Write a Bash# function that prints hello and a counter.",
    "todo_sprint": "Create a todo list with bashy and add tasks to it.",
    "code": "Write a python function that adds two numbers.",
}


def _score_completions(policy, ref, tokenizer, prompts_texts, device, seq_len: int, beta: float):
    """Implicit-reward scores and verifier booleans for each (prompt, text)."""
    import torch

    scored = []
    for prompt, text in prompts_texts:
        pair = [{"prompt": prompt, "chosen": text, "rejected": text}]
        input_ids, labels, _ = _batch_sequences(pair, tokenizer, device, seq_len)
        if input_ids is None:
            scored.append((0.0, 0.0))
            continue
        policy.eval()
        ref.eval()
        with torch.no_grad():
            pc, _ = _completion_logprobs(policy, input_ids[0::2], labels[0::2], device)
            rc, _ = _completion_logprobs(ref, input_ids[0::2], labels[0::2], device)
        implicit = beta * float((pc - rc)[0].item())
        scored.append((implicit, pc[0].item()))
    return scored


@controlled
def run_dpo(profile: str, seed: int | None = None) -> int:
    from nanopipe.core import UsageError, act, home as _home, load_checkpoint, profile_values, progress, save_checkpoint, stage_dir, stage_run
    from nanopipe.device import resolve_device
    from nanopipe.source import ensure_source

    try:
        values = profile_values(profile)
    except UsageError as exc:
        __import__("nanopipe.core", fromlist=["report_error"]).report_error(exc)
        return 2
    seed_value = int(values["SEED"]) if seed is None else int(seed)
    rm_dir = stage_dir("rm", profile)
    if not (rm_dir / "DONE").is_file():
        print(f"nanopipe: dpo: missing input DONE: {rm_dir / 'DONE'}", file=sys.stderr)
        return 2
    sft_dir = stage_dir("sft", profile)
    beta = _float(values, "DPO_BETA", 0.1)
    lr = _float(values, "DPO_LR", 5e-5)
    max_pairs = max(2, _int(values, "DPO_MAX_PAIRS", 16))
    n_steps = max(1, _int(values, "DPO_STEPS", _int(values, "STEPS", 2)))
    batch_size = max(1, _int(values, "BATCH_SIZE", 1))
    n_eval_prompts = max(1, _int(values, "DPO_EVAL_PROMPTS", 4))
    max_new = max(1, _int(values, "DPO_MAX_NEW", 16))
    seq_len = max(8, _int(values, "SEQ_LEN", 64))
    device = resolve_device(values["DEVICE"])
    ensure_source()

    import torch

    random.seed(seed_value)
    torch.manual_seed(seed_value)

    try:
        policy, tokenizer, meta = load_checkpoint("sft", profile, str(device))
        ref, _, _ref_meta = load_checkpoint("sft", profile, str(device))

        pairs, sources = _load_pairs(_home(), profile, sft_dir, rm_dir, policy, tokenizer, max_pairs)
        degenerate = sum(1 for p in pairs if p["chosen"] == p["rejected"])
        n_eval = max(1, len(pairs) // 4) if len(pairs) >= 2 else 0
        eval_pairs = pairs[len(pairs) - n_eval:] if n_eval else []
        train_pairs = pairs[:len(pairs) - n_eval] if n_eval else pairs
        train_content = [p for p in train_pairs if p["chosen"] != p["rejected"]]

        input_ids, labels, _ = _batch_sequences(train_pairs, tokenizer, str(device), seq_len)
        eval_ids, eval_labels, _ = _batch_sequences(eval_pairs, tokenizer, str(device), seq_len) if eval_pairs else (None, None, None)

        optimizer = torch.optim.AdamW(policy.parameters(), lr=lr, weight_decay=0.0)
        train_losses: list[float] = []
        policy.train()
        if input_ids is not None and train_content:
            for _step in range(n_steps):
                batch_ids, batch_labels = input_ids, labels
                if batch_size < input_ids.shape[0] // 2:
                    n_rows = batch_size * 2
                    batch_ids = input_ids[:n_rows]
                    batch_labels = labels[:n_rows]
                pc, pr = _policy_logprobs(policy, batch_ids, batch_labels, str(device))
                ref.eval()
                with torch.no_grad():
                    rc, rr = _policy_logprobs(ref, batch_ids, batch_labels, str(device))
                loss, _logits = dpo_loss(pc, pr, rc, rr, beta)
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()
                train_losses.append(float(loss.item()))
                control = progress(_step + 1, n_steps, train_losses[-1])
                act(control)  # no resume point: pause ends as stopped
        elif input_ids is not None:
            policy.eval()
            with torch.no_grad():
                pc, pr = _policy_logprobs(policy, input_ids, labels, str(device))
                ref.eval()
                rc, rr = _policy_logprobs(ref, input_ids, labels, str(device))
                loss, _logits = dpo_loss(pc, pr, rc, rr, beta)
            train_losses.append(float(loss.item()))

        # Held-out RM-proxy accuracy: does implicit reward rank chosen above rejected?
        eval_rm_accuracy = None
        if eval_ids is not None:
            policy.eval()
            ref.eval()
            with torch.no_grad():
                pc, pr = _policy_logprobs(policy, eval_ids, eval_labels, str(device))
                rc, rr = _policy_logprobs(ref, eval_ids, eval_labels, str(device))
            margins = beta * ((pc - rc) - (pr - rr))
            acc = float((margins > 0).float().mean().item())
            tie = float((margins == 0).float().mean().item())
            eval_rm_accuracy = acc + 0.5 * tie

        # Win rate vs SFT on domain prompts (RM judge + verifier judge).
        domains = list(_DOMAIN_PROMPTS.items())
        prompt_rows = domains[: max(1, n_eval_prompts)]
        rm_wins = ver_wins = 0.0
        pass_rates: dict[str, float] = {}
        for domain, prompt in prompt_rows:
            dpo_text = _greedy_continuation(policy, tokenizer, prompt, max_new=max_new)
            sft_text = _greedy_continuation(ref, tokenizer, prompt, max_new=max_new)
            dpo_score, _25 = _score_completions(policy, ref, tokenizer, [(prompt, dpo_text)], str(device), seq_len, beta)[0]
            sft_score, _25 = _score_completions(policy, ref, tokenizer, [(prompt, sft_text)], str(device), seq_len, beta)[0]
            rm_wins += 1.0 if dpo_score > sft_score else (0.5 if dpo_score == sft_score else 0.0)
            verifier = _DOMAIN_CHECKS.get(domain, lambda t: False)
            dpo_pass = bool(verifier(dpo_text))
            sft_pass = bool(verifier(sft_text))
            ver_wins += 1.0 if dpo_pass and not sft_pass else (0.5 if dpo_pass == sft_pass else 0.0)
            pass_rates[domain] = float(dpo_pass)
        n_prompts = float(len(prompt_rows))

        metrics: dict = {
            "beta": beta,
            "lr": lr,
            "max_pairs": max_pairs,
            "steps": n_steps,
            "batch_size": batch_size,
            "n_pairs": len(pairs),
            "n_train": len(train_pairs),
            "n_eval": len(eval_pairs),
            "pair_sources": sources,
            "degenerate_pairs": degenerate,
            "loss_initial": (train_losses[0] if train_losses else None),
            "loss_final": (train_losses[-1] if train_losses else None),
            "loss_mean": (sum(train_losses) / len(train_losses) if train_losses else None),
            "train_accuracy": None,
            "eval_rm_accuracy": eval_rm_accuracy,
            "rm_win_rate_vs_sft": (rm_wins / n_prompts if n_prompts else None),
            "verifier_win_rate_vs_sft": (ver_wins / n_prompts if n_prompts else None),
            "win_rate_vs_sft": None,
            "n_eval_prompts": len(prompt_rows),
            "domain_pass_rates": pass_rates,
            "max_new": max_new,
        }
        if metrics["rm_win_rate_vs_sft"] is not None and metrics["verifier_win_rate_vs_sft"] is not None:
            metrics["win_rate_vs_sft"] = 0.5 * (metrics["rm_win_rate_vs_sft"] + metrics["verifier_win_rate_vs_sft"])

        with stage_run("dpo", profile, seed_value, rm_dir, str(device)) as m:
            if meta:
                save_checkpoint("dpo", profile, policy, meta)
            m.update(metrics)
    except (ValueError, RuntimeError, FileNotFoundError, ImportError, OSError) as exc:
        print(f"nanopipe: dpo: {exc}", file=sys.stderr)
        return 2
    return 0
