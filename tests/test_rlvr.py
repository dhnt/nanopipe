"""RLVR objective, real verifiers, and fixture-to-checkpoint CPU gate."""
import json
from pathlib import Path

import pytest
import torch

from nanopipe.core import fixture, load_checkpoint, stage_dir
from nanopipe.stages.rlvr import answer, dapo_loss, eligible, log_probs, reward, rollout, run


def test_clip_higher_token_mean_and_prompt_mask():
    ratio = torch.tensor([[1.25, 1.4, 9.0], [0.6, 1.0, 9.0]])
    new = ratio.log().requires_grad_()
    mask = torch.tensor([[1., 1., 0.], [1., 0., 0.]])
    loss = dapo_loss(new, torch.zeros_like(new), torch.tensor([1., -1.]), mask)
    assert loss.item() == pytest.approx(-(1.25 + 1.28 - .8) / 3)
    loss.backward()
    assert new.grad[0, 0] != 0
    assert new.grad[0, 1] == 0
    assert torch.equal(new.grad[:, 2], torch.zeros(2))


def test_pass_rate_filter_and_answer():
    assert eligible([1] + [0] * 9)
    assert eligible([1] * 8 + [0] * 2)
    assert not eligible([1] * 9 + [0])
    assert not eligible([0] * 10)
    assert answer('reason 7, then #### 1,234') == '1234'
    assert answer('1234') is None


def test_real_verifiers():
    tasks = json.loads((Path(__file__).resolve().parents[1] / 'data/rlvr/tiny.json').read_text())
    for task in tasks:
        assert reward(task, '1', tiny=True) == 1
        assert reward(task, '0', tiny=True) == 0
        assert reward(task, 'raise SystemExit(0)', tiny=True) == 0


def test_tiny_updates_checkpoint_and_records_metrics(tmp_path, monkeypatch):
    monkeypatch.setenv('NANOPIPE_HOME', str(tmp_path))
    fixture('tiny')
    before, tokenizer, _ = load_checkpoint('dpo', 'tiny')
    tokens, mask, completions = rollout(before, tokenizer, {'prompt': 'Count apples.'},
                                       2, 2, 'cpu')
    assert len(completions) == 2
    assert 2 <= mask.sum() <= 4
    assert torch.isfinite(log_probs(before, tokens)).all()
    assert run('tiny') == 0
    directory = stage_dir('rlvr', 'tiny')
    after, _, meta = load_checkpoint('rlvr', 'tiny')
    assert not torch.equal(before.lm_head.weight, after.lm_head.weight)
    assert meta['rlvr']['updates'] == 2
    assert (directory / 'DONE').is_file()
    metrics = json.loads((directory / 'metrics.json').read_text())['metrics']
    curve = json.loads((directory / 'reward_curve.json').read_text())
    assert len(curve) == metrics['updates']
    assert all(.1 <= point['reward'] <= .8 for point in curve)
    for domain in ('code', 'bashsharp', 'gsm8k'):
        assert metrics[f'{domain}_pass_delta'] == pytest.approx(
            metrics[f'{domain}_pass_after'] - metrics[f'{domain}_pass_before'])
    (stage_dir('dpo', 'tiny') / 'DONE').unlink()
    assert run('tiny') == 2


def test_exhausted_sampling_cannot_publish_done(tmp_path, monkeypatch):
    monkeypatch.setenv('NANOPIPE_HOME', str(tmp_path))
    fixture('tiny')
    monkeypatch.setattr('nanopipe.stages.rlvr.reward', lambda *a, **k: 0.)
    assert run('tiny') == 2
    assert not (stage_dir('rlvr', 'tiny') / 'DONE').exists()


def test_sandbox_runs_check_then_execution_and_cleans_up(monkeypatch, tmp_path):
    import json
    import sys
    runtime = tmp_path / "runtime.py"
    log = tmp_path / "calls.jsonl"
    runtime.write_text("import json,sys\nwith open(sys.argv[1], 'a') as f: f.write(json.dumps(sys.argv[2:]) + '\\n')\n")
    monkeypatch.setenv("RLVR_CONTAINER_CMD", f"{sys.executable} {runtime} {log}")
    task = {'domain': 'bashsharp', 'tests': 'test 1 = 1'}
    assert reward(task, 'echo example', image='sandbox@sha256:test') == 1
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    runs = [cmd for cmd in calls if cmd[0] == 'run']
    assert len(runs) == 2
    assert '--check' in runs[0] and '--check' not in runs[1]
    assert all('--network=none' in cmd and '--read-only' in cmd for cmd in runs)
    assert len([cmd for cmd in calls if cmd[0] == 'rm']) == 2


def test_sandbox_timeout_is_failure_and_removed(monkeypatch, tmp_path):
    import json
    import sys
    runtime = tmp_path / "runtime.py"
    log = tmp_path / "calls.jsonl"
    runtime.write_text("import json,sys,time\nwith open(sys.argv[1], 'a') as f: f.write(json.dumps(sys.argv[2:]) + '\\n')\nif sys.argv[2] == 'run': time.sleep(30)\n")
    monkeypatch.setenv("RLVR_CONTAINER_CMD", f"{sys.executable} {runtime} {log}")
    assert reward({'domain': 'code'}, 'while True: pass', image='sandbox@sha256:test') == 0
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    assert calls[-1][:2] == ['rm', '-f']


def test_exhausted_dynamic_sampling_still_writes_checkpoint(tmp_path, monkeypatch):
    """With RLVR_ON_EXHAUSTED=pass, a policy with no learnable prompt records it and hands the checkpoint on."""
    import json
    import subprocess
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    env = dict(__import__("os").environ, NANOPIPE_HOME=str(tmp_path), RLVR_STEPS="1", RLVR_MAX_ATTEMPTS="1")
    subprocess.run([str(root / "nanopipe"), "fixture", "--profile", "tiny"], cwd=root, env=env, check=True,
                   capture_output=True)
    import nanopipe.stages.rlvr as rlvr
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    monkeypatch.setenv("RLVR_STEPS", "1")
    monkeypatch.setenv("RLVR_MAX_ATTEMPTS", "1")
    monkeypatch.setenv("RLVR_ON_EXHAUSTED", "pass")
    monkeypatch.setattr(rlvr, "reward", lambda *a, **k: 0.0)  # every sample fails: no learning signal
    assert rlvr.run("tiny") == 0
    metrics = json.loads((tmp_path / "runs/tiny/09-rlvr/metrics.json").read_text())
    assert metrics["metrics"]["dynamic_sampling_exhausted"] == 1
    assert (tmp_path / "runs/tiny/09-rlvr/DONE").is_file()
