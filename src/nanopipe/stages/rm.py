"""Stage 07: a Bradley-Terry reward model on the stage-06 SFT backbone.

What the stage does, in order:

1. loads the SFT checkpoint and tokenizer named by the stage contract;
2. collects preference pairs - verifier-ranked (pass beats fail) from stage 06,
   and AI-feedback pairs ranked at run time by a judge against the committed
   constitution in `data/rm/constitution.md`;
3. splits them deterministically into train and held-out;
4. trains a scalar reward head plus the backbone with trl's Bradley-Terry loss;
5. records held-out pairwise accuracy and the reward-hacking probes;
6. writes the reward model, and passes the SFT policy through unchanged.

Why the policy passes through: stage 07 trains a *reward* model. Stage 08's
policy must start from SFT, not from a backbone that has been reshaped to emit
scalars. So `ckpt/` stays the stage-contract policy checkpoint that stage 08
loads, and the reward model is written beside it under `ckpt/reward/`:

    runs/<profile>/07-rm/ckpt/                  the SFT policy, unchanged
    runs/<profile>/07-rm/reward/                the reward model, beside ckpt/
        model_000000.pt, meta_000000.json       backbone, nanochat format
        head.pt                                 score head, pooling, max_len
    runs/<profile>/07-rm/pairs_train.jsonl      the pairs actually trained on
    runs/<profile>/07-rm/pairs_heldout.jsonl    the held-out pair set

Stages 08-10 call `load_reward_model(profile)` and then
`model.score_texts(tokenizer, [(prompt, response), ...])`.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

from ..core import ROOT, UsageError, _prepare_loader, act, checkpoint_dir, load_checkpoint, progress, stage_dir
from ..rm.bradley_terry import bradley_terry_loss, pairwise_accuracy
from ..rm.judge import make_judge
from ..rm.model import RewardHeadSpec, RewardModel, encode_batch, encode_pair_text
from ..rm.pairs import (CANDIDATE_FILE, SEED_CANDIDATES, SEED_VERIFIER, TRAJECTORY_DIR,
                        TRAJECTORY_FILE, VERIFIER_FILE, dedupe, load_trajectory_pairs,
                        load_verifier_pairs, rank_candidates, resolve_input, split, write_jsonl)
from ..rm.probes import PROBE_FILE, length_correlation, load_probes, run_probes

SEED_DIR = ROOT / "data" / "rm"
EVAL_CHUNK = 16

DEFAULTS = {
    "RM_STEPS": "60",
    "RM_LR": "0.01",
    "RM_HEAD_LR": "0.05",
    "RM_PAIR_BATCH": "8",
    "RM_HELDOUT_FRAC": "0.25",
    "RM_MAX_LEN": "1024",
    "RM_POOL": "last",
    "RM_CENTER_COEF": "0.01",
    "RM_WEIGHT_DECAY": "0.0",
    "RM_GRAD_CLIP": "1.0",
    "RM_FREEZE_BACKBONE": "0",
    "RM_JUDGE_BACKEND": "rubric",
    "RM_JUDGE_URL": "",
    "RM_JUDGE_MODEL": "",
}


def settings(values: dict[str, str]) -> dict[str, str]:
    """Profile values with the stage-07 defaults filled in, so a profile may omit any RM_ key."""
    return {key: values.get(key, default) for key, default in DEFAULTS.items()}


def reward_dir(profile: str) -> Path:
    return stage_dir("rm", profile) / "reward"


def constitution_text() -> str:
    path = SEED_DIR / "constitution.md"
    if not path.is_file():
        raise FileNotFoundError(f"rm: the constitution is missing: {path}")
    return path.read_text(encoding="utf-8")


def verifier_sources(input_path: Path) -> list[tuple[Path, callable]]:
    """Every verifier-ranked pair file stage 06 may have left, in the order read.

    `input_path` is the stage-06 run directory, so its parent is this profile's
    run root; stage 06's trajectory side stage sits beside it. Nothing here is a
    path from outside the run tree.
    """
    found = []
    flat = input_path / VERIFIER_FILE
    if flat.is_file():
        found.append((flat, load_verifier_pairs))
    trajectory = input_path.parent / TRAJECTORY_DIR / TRAJECTORY_FILE
    if trajectory.is_file():
        found.append((trajectory, load_trajectory_pairs))
    return found


def collect_pairs(input_path: Path, options: dict[str, str], transport=None):
    """Verifier pairs plus judge-ranked pairs, deduped by id. Reports where each came from."""
    sources = verifier_sources(input_path)
    if sources:
        verifier_pairs = [pair for path, loader in sources for pair in loader(path)]
        verifier_paths, verifier_from_stage = [str(path) for path, _ in sources], True
    else:
        seed, _ = resolve_input(input_path, SEED_DIR, VERIFIER_FILE, SEED_VERIFIER)
        verifier_pairs, verifier_paths, verifier_from_stage = load_verifier_pairs(seed), [str(seed)], False
    candidate_path, candidates_from_stage = resolve_input(input_path, SEED_DIR, CANDIDATE_FILE, SEED_CANDIDATES)
    judge = make_judge(options["RM_JUDGE_BACKEND"], options["RM_JUDGE_URL"],
                       options["RM_JUDGE_MODEL"], transport=transport)
    judged_pairs, ties = rank_candidates(candidate_path, constitution_text(), judge)
    pairs = dedupe(verifier_pairs + judged_pairs)
    provenance = {
        "verifier_paths": verifier_paths, "verifier_from_stage": verifier_from_stage,
        "candidate_path": str(candidate_path), "candidates_from_stage": candidates_from_stage,
        "judge_backend": options["RM_JUDGE_BACKEND"], "judge_ties_dropped": ties,
        "verifier_pairs": len(verifier_pairs), "judged_pairs": len(judged_pairs),
    }
    return pairs, provenance


def _encode(tokenizer, pairs, max_len, device):
    """One batch holding every chosen row then every rejected row, in pair order."""
    chosen = [encode_pair_text(tokenizer, pair.prompt, pair.chosen) for pair in pairs]
    rejected = [encode_pair_text(tokenizer, pair.prompt, pair.rejected) for pair in pairs]
    return encode_batch(chosen + rejected, max_len, device)


def evaluate(model, tokenizer, pairs, max_len) -> tuple[float, float, float]:
    """Pairwise accuracy, mean margin and loss over a pair set, in chunks."""
    import torch

    if not pairs:
        return 0.0, 0.0, 0.0
    was_training = model.backbone.training
    model.eval()
    accuracies, margins, losses, weights = [], [], [], []
    try:
        with torch.no_grad():
            for start in range(0, len(pairs), EVAL_CHUNK):
                chunk = pairs[start:start + EVAL_CHUNK]
                ids, mask = _encode(tokenizer, chunk, max_len, model.device)
                rewards = model.rewards(ids, mask)
                chosen, rejected = rewards[:len(chunk)], rewards[len(chunk):]
                accuracies.append(pairwise_accuracy(chosen, rejected))
                margins.append(float((chosen - rejected).mean()))
                losses.append(float(bradley_terry_loss(chosen, rejected)))
                weights.append(len(chunk))
    finally:
        if was_training:
            model.train()
    total = sum(weights)
    mean = lambda series: sum(value * weight for value, weight in zip(series, weights)) / total
    return mean(accuracies), mean(margins), mean(losses)


def heldout_length_correlation(model, tokenizer, pairs) -> float:
    """Reward against answer length over every held-out answer, chosen and rejected alike."""
    if not pairs:
        return 0.0
    answers = [(pair.prompt, pair.chosen) for pair in pairs] + [(pair.prompt, pair.rejected) for pair in pairs]
    rewards = model.score_texts(tokenizer, answers)
    return length_correlation(rewards, [len(answer) for _, answer in answers])


def train(model, tokenizer, pairs, options: dict[str, str], seed: int, max_len: int, log: list[str]) -> dict:
    """Bradley-Terry training over shuffled epochs. Returns the training numbers."""
    import torch

    steps = int(options["RM_STEPS"])
    if steps < 1:
        raise UsageError(f"rm: RM_STEPS must be at least 1: {steps}")
    batch_size = max(1, min(int(options["RM_PAIR_BATCH"]), len(pairs)))
    center = float(options["RM_CENTER_COEF"])
    clip = float(options["RM_GRAD_CLIP"])
    freeze = options["RM_FREEZE_BACKBONE"] not in ("0", "", "false", "no")

    # `lm_head` never reaches the reward: the head reads the hidden state that feeds
    # it and the logits are discarded. Leaving it out of the optimizer keeps the
    # reward model from carrying optimizer state for a tensor that cannot move.
    head_names = {name for name, _ in model.backbone.lm_head.named_parameters(prefix="lm_head")}
    trunk = []
    for name, parameter in model.backbone.named_parameters():
        if name in head_names:
            parameter.requires_grad_(False)
        else:
            trunk.append(parameter)
    groups = [{"params": list(model.score.parameters()), "lr": float(options["RM_HEAD_LR"])}]
    if freeze:
        for parameter in trunk:
            parameter.requires_grad_(False)
    else:
        groups.append({"params": trunk, "lr": float(options["RM_LR"])})
    optimizer = torch.optim.AdamW(groups, betas=(0.9, 0.95),
                                  weight_decay=float(options["RM_WEIGHT_DECAY"]))

    model.train()
    shuffler = random.Random(seed)
    order: list = []
    first_loss, last_loss = 0.0, 0.0
    for step in range(steps):
        if len(order) < batch_size:
            order = list(range(len(pairs)))
            shuffler.shuffle(order)
        batch = [pairs[index] for index in order[:batch_size]]
        order = order[batch_size:]
        ids, mask = _encode(tokenizer, batch, max_len, model.device)
        rewards = model.rewards(ids, mask)
        loss = bradley_terry_loss(rewards[:len(batch)], rewards[len(batch):], center)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        if clip > 0:
            torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad], clip)
        optimizer.step()
        last_loss = float(loss.detach())
        if step == 0:
            first_loss = last_loss
        control = progress(step + 1, steps, last_loss)
        act(control)  # no resume point: pause ends as stopped
        if step % max(1, steps // 5) == 0 or step == steps - 1:
            log.append(f"step {step + 1}/{steps} loss {last_loss:.4f}")
    model.eval()
    return {"steps": float(steps), "pair_batch": float(batch_size),
            "first_loss": first_loss, "final_loss": last_loss,
            "backbone_frozen": 1.0 if freeze else 0.0,
            "trained_params": float(sum(p.numel() for p in model.parameters() if p.requires_grad))}


def copy_policy(profile: str) -> dict:
    """Pass the stage-06 policy through byte for byte, and return its meta.

    A file copy rather than a load-and-resave: stage 07 does not touch the
    policy, so round-tripping it through a model on this stage's device would
    only risk changing a dtype. Returns the policy meta the reward head needs
    (`n_embd`, `sequence_len`).
    """
    import shutil
    from nanochat.checkpoint_manager import find_last_step

    source = checkpoint_dir("sft", profile)
    target = checkpoint_dir("rm", profile)
    target.mkdir(parents=True, exist_ok=True)
    step = find_last_step(str(source))
    shutil.copy2(source / f"model_{step:06d}.pt", target / "model_000000.pt")
    shutil.copy2(source / f"meta_{step:06d}.json", target / "meta_000000.json")
    return json.loads((target / "meta_000000.json").read_text(encoding="utf-8"))


def save_reward_model(profile: str, model, meta: dict) -> None:
    import torch
    from nanochat.checkpoint_manager import save_checkpoint as nanochat_save

    directory = reward_dir(profile)
    directory.mkdir(parents=True, exist_ok=True)
    nanochat_save(str(directory), 0, model.backbone.state_dict(), None, meta)
    torch.save(model.head_state(), directory / "head.pt")


def fixture_reward(profile: str, backbone, meta: dict) -> None:
    from nanopipe.rm.model import RewardHeadSpec, RewardModel
    save_reward_model(profile, RewardModel(backbone, RewardHeadSpec(n_embd=backbone.config.n_embd)), meta)


def load_reward_model(profile: str, device: str = "cpu"):
    """The stage-07 entry point for stages 08-10.

    Returns a `RewardModel`; score candidate answers with
    `model.score_texts(tokenizer, [(prompt, response), ...])`. The tokenizer is
    returned alongside it so callers do not have to find it themselves.
    """
    import torch
    from nanochat.checkpoint_manager import build_model, find_last_step

    directory = reward_dir(profile)
    head_path = directory / "head.pt"
    if not head_path.is_file():
        raise UsageError(f"rm: no reward model at {directory}; run stage 07 for profile {profile}")
    _prepare_loader(profile)
    backbone, tokenizer, meta = build_model(str(directory), find_last_step(str(directory)),
                                            torch.device(device), "eval")
    state = torch.load(head_path, map_location=device, weights_only=True)
    return RewardModel.from_head_state(backbone, state), tokenizer, meta


def run_stage(profile: str, seed: int, device: str, input_path: Path, values: dict[str, str],
              metrics: dict, transport=None) -> None:
    """The handler `nanopipe.core.run_stage` calls for stage 07."""
    import torch

    options = settings(values)
    torch.manual_seed(seed)
    directory = stage_dir("rm", profile)
    log: list[str] = [f"rm: profile {profile} seed {seed} device {device}"]

    pairs, provenance = collect_pairs(input_path, options, transport=transport)
    if len(pairs) < 4:
        raise UsageError(f"rm: {len(pairs)} usable preference pairs is too few to train or hold out")
    train_pairs, heldout_pairs = split(pairs, float(options["RM_HELDOUT_FRAC"]))
    if not train_pairs or not heldout_pairs:
        raise UsageError("rm: the train/held-out split left one side empty; adjust RM_HELDOUT_FRAC")
    write_jsonl(directory / "pairs_train.jsonl", train_pairs)
    write_jsonl(directory / "pairs_heldout.jsonl", heldout_pairs)
    log.append(f"pairs: {provenance['verifier_pairs']} verifier + {provenance['judged_pairs']} judged "
               f"({provenance['judge_backend']}, {provenance['judge_ties_dropped']} ties dropped) "
               f"-> {len(train_pairs)} train / {len(heldout_pairs)} held out")
    for path in provenance["verifier_paths"]:
        log.append(f"verifier pairs from {path}")
    log.append(f"candidate pairs from {provenance['candidate_path']}")

    # The policy is copied, not loaded: the reward model is the only thing trained here,
    # so only one backbone is ever in memory.
    policy_meta = copy_policy(profile)
    sequence_len = int(policy_meta["model_config"]["sequence_len"])
    max_len = min(int(options["RM_MAX_LEN"]), sequence_len)
    if max_len < int(options["RM_MAX_LEN"]):
        log.append(f"RM_MAX_LEN clamped from {options['RM_MAX_LEN']} to the backbone context {sequence_len}")
    spec = RewardHeadSpec(n_embd=int(policy_meta["model_config"]["n_embd"]),
                          pool=options["RM_POOL"], max_len=max_len)
    backbone, tokenizer, _ = load_checkpoint("sft", profile, device)
    model = RewardModel(backbone, spec)

    training = train(model, tokenizer, train_pairs, options, seed, max_len, log)
    train_accuracy, train_margin, train_loss = evaluate(model, tokenizer, train_pairs, max_len)
    heldout_accuracy, heldout_margin, heldout_loss = evaluate(model, tokenizer, heldout_pairs, max_len)
    probe_results = run_probes(model, tokenizer, load_probes(SEED_DIR / PROBE_FILE))
    correlation = heldout_length_correlation(model, tokenizer, heldout_pairs)

    metrics.update(training)
    metrics.update(probe_results)
    metrics.update({
        "pairs_total": float(len(pairs)),
        "pairs_verifier": float(provenance["verifier_pairs"]),
        "pairs_judged": float(provenance["judged_pairs"]),
        "pairs_train": float(len(train_pairs)),
        "pairs_heldout": float(len(heldout_pairs)),
        "judge_ties_dropped": float(provenance["judge_ties_dropped"]),
        "judge_backend_is_local": 1.0 if options["RM_JUDGE_BACKEND"] == "local" else 0.0,
        "pairs_from_previous_stage": 1.0 if provenance["verifier_from_stage"] else 0.0,
        "max_len": float(max_len),
        "pool_is_mean": 1.0 if spec.pool == "mean" else 0.0,
        "train_pairwise_accuracy": train_accuracy,
        "train_mean_margin": train_margin,
        "train_loss": train_loss,
        "heldout_pairwise_accuracy": heldout_accuracy,
        "heldout_mean_margin": heldout_margin,
        "heldout_loss": heldout_loss,
        "heldout_above_chance": 1.0 if heldout_accuracy > 0.5 else 0.0,
        "heldout_reward_length_pearson": correlation,
    })

    meta = dict(policy_meta)
    meta["reward_model"] = {
        "stage": "rm", "profile": profile, "seed": seed,
        "spec": {"n_embd": spec.n_embd, "pool": spec.pool, "max_len": spec.max_len},
        "pairs": {key: provenance[key] for key in
                  ("verifier_paths", "verifier_from_stage", "candidate_path",
                   "candidates_from_stage", "judge_backend", "judge_ties_dropped")},
        "constitution": str(SEED_DIR / "constitution.md"),
        "heldout_pairwise_accuracy": heldout_accuracy,
        "probe_pass_rates": {key: value for key, value in probe_results.items() if key.endswith("pass_rate")},
        "entry_point": "nanopipe.stages.rm.load_reward_model",
    }
    save_reward_model(profile, model, meta)
    log.append(f"policy passed through unchanged -> {checkpoint_dir('rm', profile)}")
    log.append(f"reward model -> {reward_dir(profile)}")
    log.append(f"held-out pairwise accuracy {heldout_accuracy:.3f} over {len(heldout_pairs)} pairs")
    log.append("probes: " + ", ".join(
        f"{kind} {probe_results[f'probe_{kind}_pass_rate']:.3f}" for kind in ("length", "formatting", "refusal")))
    (directory / "log.txt").write_text("\n".join(log) + "\n", encoding="utf-8")


__all__ = ["load_reward_model", "run_stage", "settings", "collect_pairs", "reward_dir"]
