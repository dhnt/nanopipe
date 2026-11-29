"""Bounded GRPO/DAPO extension of nanochat's chat_rl training approach.

Original implementation; imports the pinned MIT nanochat model, without vendoring.
Tiny uses a two-token constrained policy; smoke uses unrestricted autoregression.
"""
from __future__ import annotations

import json
import shutil
import os
import re
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import torch

from nanopipe.core import (BY_NAME, UsageError, load_checkpoint, profile_values,
                           save_checkpoint, stage_dir, stage_run)
from nanopipe.device import resolve_device


def dapo_loss(new, old, advantages, mask, low=0.2, high=0.28):
    """Global token mean, including both positive and negative advantages."""
    ratio = (new - old).exp()
    unclipped = ratio * advantages[:, None]
    clipped = ratio.clamp(1 - low, 1 + high) * advantages[:, None]
    return -(torch.minimum(unclipped, clipped) * mask).sum() / mask.sum().clamp_min(1)


def eligible(rewards):
    return 0.1 <= sum(rewards) / len(rewards) <= 0.8


def answer(text):
    matches = re.findall(r"####\s*([-+]?\d[\d,]*(?:\.\d+)?)", text)
    return matches[-1].replace(',', '') if matches else None


def reward(task, completion, tiny=False, image=None):
    if task['domain'] == 'gsm8k':
        return float(answer(task.get('prefix', '') + completion) == answer(task['answer']))
    # Tiny runs only these authored, finite programs. No arbitrary local execution.
    if tiny and completion not in ('0', '1'):
        return 0.0
    if not tiny and not image:
        raise UsageError('RLVR_SANDBOX_IMAGE is required for generated code')
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        root.chmod(0o755)
        code = task.get('prefix', '') + completion + '\n' + task.get('tests', '')
        filename = 'solution.py' if task['domain'] == 'code' else 'solution.bsh'
        (root / filename).write_text(code, encoding="utf-8")
        commands = ([[sys.executable if tiny else 'python', filename]] if task['domain'] == 'code'
                    else [['bashy', '--bashsharp', '--check', filename],
                          ['bashy', '--bashsharp', filename]])
        try:
            for command in commands:
                container = 'nanopipe-rlvr-' + uuid.uuid4().hex
                if not tiny:
                    runtime = os.environ.get('RLVR_CONTAINER_CMD', 'podman').split()  # 'bashy oci' on Windows
                    command = [*runtime, 'run', '--rm', '--name', container, '--network=none', '--read-only',
                               '--cap-drop=ALL', '--security-opt=no-new-privileges',
                               '--pids-limit=32', '--memory=256m', '--cpus=1',
                               '--user=65534:65534', '-v', f'{root}:/work:ro',
                               '-w', '/work', image, *command]
                # Discard untrusted output; Bash# assertions encode expected outcome.
                try:
                    result = subprocess.run(command, cwd=root, stdin=subprocess.DEVNULL,
                                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                            timeout=10)
                finally:
                    if not tiny:
                        subprocess.run([*os.environ.get('RLVR_CONTAINER_CMD', 'podman').split(), 'rm', '-f', container],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
                if not tiny and result.returncode in (125, 126, 127):
                    raise UsageError('RLVR sandbox infrastructure failed')
                if result.returncode:
                    return 0.0
            return 1.0
        except subprocess.TimeoutExpired:
            return 0.0


def _forward(model, tokens):
    """Run the model; on CUDA/ROCm under bf16 autocast (nanochat keeps its rotary buffers in bf16 there)."""
    if tokens.device.type == 'cuda':
        with torch.autocast('cuda', dtype=torch.bfloat16):
            return model(tokens)
    return model(tokens)


def log_probs(model, tokens, allowed=None):
    logits = _forward(model, tokens[:, :-1]).float()
    if allowed is not None:
        logits = logits[..., allowed]
        targets = (tokens[:, 1:, None] == torch.tensor(allowed, device=tokens.device)).long().argmax(-1)
    else:
        targets = tokens[:, 1:]
    return logits.log_softmax(-1).gather(-1, targets[..., None]).squeeze(-1)


@torch.no_grad()
def rollout(model, tokenizer, task, group, max_new, device, allowed=None):
    if allowed is None:
        prompt = tokenizer.render_for_completion(
            {'messages': [{'role': 'user', 'content': task['prompt']},
                          {'role': 'assistant', 'content': ''}]})
        prompt += tokenizer.encode(task.get('prefix', ''))
    else:
        prompt = tokenizer.encode(task['prompt'] + '\n' + task.get('prefix', ''))
    prompt = prompt[-(model.config.sequence_len - max_new):]
    tokens = torch.tensor([prompt] * group, device=device)
    end = tokenizer.encode_special('<|assistant_end|>')
    active = torch.ones(group, dtype=torch.bool, device=device)
    masks = []
    for _ in range(max_new):
        logits = _forward(model, tokens)[:, -1].float()
        if allowed is not None:
            logits = logits[:, allowed]
        sample = torch.multinomial(logits.softmax(-1), 1)
        if allowed is not None:
            sample = torch.tensor(allowed, device=device)[sample]
        masks.append(active.clone())
        sample = torch.where(active[:, None], sample, end)
        tokens = torch.cat((tokens, sample), dim=1)
        active &= sample[:, 0] != end
        if not active.any():
            break
    mask = torch.zeros_like(tokens[:, 1:], dtype=torch.float)
    mask[:, len(prompt)-1:] = torch.stack(masks, dim=1)
    completions = [tokenizer.decode(row[len(prompt):][m.bool()].tolist()).replace('<|assistant_end|>', '')
                   for row, m in zip(tokens, mask[:, len(prompt)-1:])]
    return tokens, mask, completions


def train(profile, seed=None):
    values = profile_values(profile)
    seed = int(values['SEED']) if seed is None else seed
    upstream = os.environ.get('NANOPIPE_INPUT_STAGE') or max(
        (s for s in BY_NAME.values() if s['kind'] == 'checkpoint' and s['order'] < BY_NAME['rlvr']['order']),
        key=lambda s: s['order'])['name']
    input_path = stage_dir(upstream, profile)
    if not (input_path / 'DONE').is_file():
        raise UsageError('rlvr: missing input DONE')
    device = str(resolve_device(values['DEVICE']))
    with stage_run('rlvr', profile, seed, input_path, device) as metrics:
        run_stage(profile=profile, seed=seed, device=device, input_path=input_path,
                  values=values, metrics=metrics)


def run_stage(*, profile, seed, device, input_path, values, metrics):
    upstream = os.environ.get('NANOPIPE_INPUT_STAGE') or max(
        (s for s in BY_NAME.values() if s['kind'] == 'checkpoint' and s['order'] < BY_NAME['rlvr']['order']),
        key=lambda s: s['order'])['name']
    tiny = profile == 'tiny'
    seed_tasks = Path(__file__).resolve().parents[3] / 'data/rlvr/tiny.json'
    tasks_path = seed_tasks if tiny else input_path / 'rlvr_tasks.json'
    if not tiny and not tasks_path.is_file():
        # No RLVR task builder yet (a pass-1 gap): the committed smoke task set stands in.
        tasks_path = seed_tasks.with_name('smoke.json')
    metrics['tasks_source'] = 'input' if tasks_path.parent == input_path else 'seed'
    tasks = json.loads(tasks_path.read_text(encoding="utf-8"))
    image = os.environ.get('RLVR_SANDBOX_IMAGE')
    if not tiny and (not image or '@sha256:' not in image):
        raise UsageError('set RLVR_SANDBOX_IMAGE to a pinned image with python and bashy')
    eval_path = input_path / 'rlvr_eval_tasks.json'
    eval_tasks = json.loads(eval_path.read_text(encoding="utf-8")) if not tiny and eval_path.is_file() else tasks
    for task in tasks + eval_tasks:
        if task.get('domain') not in ('code', 'bashsharp', 'gsm8k') or not task.get('prompt'):
            raise UsageError('invalid RLVR task domain or prompt')
        if task['domain'] == 'gsm8k' and answer(task.get('answer', '')) is None:
            raise UsageError('GSM8K task needs a #### answer')
        if not tiny and task['domain'] != 'gsm8k' and not task.get('tests'):
            raise UsageError('code and Bash# tasks need executable tests')
    if not eval_tasks:
        raise UsageError('empty RLVR evaluation tasks')
    torch.manual_seed(seed)
    torch.set_num_threads(1)
    steps = int(values.get('RLVR_STEPS', 2 if tiny else 20))
    group = int(values.get('RLVR_GROUP_SIZE', 8))
    max_new = int(values.get('RLVR_MAX_NEW_TOKENS', 1 if tiny else 128))
    attempts = int(values.get('RLVR_MAX_ATTEMPTS', 24))
    epochs = int(values.get('RLVR_UPDATE_EPOCHS', 2))
    low = float(values.get('RLVR_CLIP_LOW', '.2'))
    high = float(values.get('RLVR_CLIP_HIGH', '.28'))
    if not 0 < low < high < 1:
        raise UsageError('RLVR clipping requires 0 < low < high < 1')
    if min(steps, group - 1, max_new, attempts, epochs) < 1 or not tasks:
        raise UsageError('invalid RLVR budget or empty tasks')
    model, tokenizer, meta = load_checkpoint(upstream, profile, device)
    if torch.device(device).type != 'cuda':
        model.float()  # CPU: fp32 throughout. GPU: keep the checkpoint's dtypes and use autocast.
    model.eval()
    if max_new >= model.config.sequence_len:
        raise UsageError('RLVR_MAX_NEW_TOKENS must be below sequence length')
    allowed = [tokenizer.encode(x)[0] for x in ('0', '1')] if tiny else None
    optimizer = torch.optim.AdamW(model.parameters(), lr=float(values.get('RLVR_LR', '0.0001')))
    def sample(task):
        tokens, mask, completions = rollout(model, tokenizer, task, group, max_new, device, allowed)
        rewards = [reward(task, c, tiny, image) for c in completions]
        return tokens, mask, rewards
    def evaluate():
        result = {}
        # Identical RNG stream before/after; independent of the training stream.
        with torch.random.fork_rng(devices=[torch.cuda.current_device()] if device == 'cuda' else []):
            torch.manual_seed(seed + 10000)
            for domain in sorted({t['domain'] for t in eval_tasks}):
                rewards = [r for t in eval_tasks if t['domain'] == domain for r in sample(t)[2]]
                result[domain] = sum(rewards) / len(rewards)
        return result
    before = evaluate()
    curve = []
    rejected = 0
    exhausted = False
    for step in range(steps):
        for attempt in range(attempts):
            task = tasks[(step + attempt) % len(tasks)]
            tokens, mask, rewards = sample(task)
            if eligible(rewards):
                break
            rejected += 1
        else:
            # No prompt with a learning signal (every group all-pass or all-fail). The default refuses
            # to publish a checkpoint RL never touched; RLVR_ON_EXHAUSTED=pass (the smoke profile) stops
            # updating, records it, and hands the checkpoint on.
            if os.environ.get('RLVR_ON_EXHAUSTED', values.get('RLVR_ON_EXHAUSTED', 'fail')) != 'pass':
                raise UsageError('dynamic sampling exhausted: no prompt in pass-rate range 0.1-0.8')
            exhausted = True
            break
        advantages = torch.tensor(rewards, device=device)
        advantages -= advantages.mean()
        old = log_probs(model, tokens, allowed).detach()
        for _ in range(epochs):
            loss = dapo_loss(log_probs(model, tokens, allowed), old, advantages, mask,
                             low, high)
            if not torch.isfinite(loss):
                raise UsageError("nonfinite RLVR loss")
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
        curve.append({'step': step, 'reward': sum(rewards) / group, 'loss': loss.item()})
    after = evaluate()
    metrics.update(updates=len(curve), rejected_groups=rejected, dynamic_sampling_exhausted=int(exhausted),
                   reward_start=curve[0]['reward'] if curve else None,
                   reward_end=curve[-1]['reward'] if curve else None,
                   loss=curve[-1]['loss'] if curve else None, constrained_policy=int(tiny))
    for domain in before:
        metrics.update({f'{domain}_pass_before': before[domain], f'{domain}_pass_after': after[domain],
                        f'{domain}_pass_delta': after[domain] - before[domain]})
    directory = stage_dir('rlvr', profile)
    (directory / 'reward_curve.json').write_text(json.dumps(curve, indent=2) + '\n', encoding="utf-8")
    save_checkpoint('rlvr', profile, model, {**meta, 'rlvr': {'updates': len(curve), 'constrained_policy': tiny}})



def run(profile, seed=None):
    try:
        train(profile, seed)
        return 0
    except (UsageError, ValueError, RuntimeError, OSError, ImportError) as exc:
        print(f'nanopipe: {exc}', file=sys.stderr)
        return 2
