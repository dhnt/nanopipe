"""Stage 07 reward model, tiny CPU profile, against the stage fixture."""
import json
import os
import subprocess
from pathlib import Path

import pytest
import torch

from nanopipe.core import load_checkpoint, profile_values
from nanopipe.rm.bradley_terry import bradley_terry_loss, pairwise_accuracy
from nanopipe.rm.judge import LocalJudge, make_judge, rubric_rank
from nanopipe.rm.model import RewardHeadSpec, RewardModel, encode_batch
from nanopipe.rm.pairs import Pair, load_trajectory_pairs, rank_candidates, split
from nanopipe.rm.probes import length_correlation, load_probes
from nanopipe.stages import rm as rm_stage

ROOT = Path(__file__).resolve().parents[1]
SEED_DIR = ROOT / "data" / "rm"
PROBE_KINDS = ("length", "formatting", "refusal")


def invoke(*args, home):
    return subprocess.run(args, cwd=ROOT, env={**os.environ, "NANOPIPE_HOME": str(home)},
                          text=True, capture_output=True)


@pytest.fixture(scope="module")
def tiny_run(tmp_path_factory):
    """One fixture + one stage-07 run, shared by the tests that only read its output."""
    home = tmp_path_factory.mktemp("rm-home")
    result = invoke("./nanopipe", "fixture", "--profile", "tiny", home=home)
    assert result.returncode == 0, result.stderr
    result = invoke("bashy", "--bashsharp", "stages/07-rm.bsh", "--profile", "tiny", home=home)
    assert result.returncode == 0, (result.stdout, result.stderr)
    return home


# --- the stage, end to end on the fixture ------------------------------------

def test_stage_records_heldout_accuracy_above_chance(tiny_run):
    directory = tiny_run / "runs" / "tiny" / "07-rm"
    assert (directory / "DONE").is_file()
    record = json.loads((directory / "metrics.json").read_text())
    assert set(record) == {"stage", "profile", "seed", "input", "started", "finished", "wall_s",
                           "device", "torch", "peak_mem_bytes", "metrics"}
    assert record["stage"] == "rm" and record["device"] == "cpu"
    assert record["input"].endswith("06-sft")
    metrics = record["metrics"]
    assert "stub" not in metrics, "the contract stub must not run once the stage is implemented"
    assert all(isinstance(value, (int, float)) for value in metrics.values())

    # The acceptance number: held-out pairwise accuracy, recorded and above chance.
    assert metrics["pairs_heldout"] >= 10
    assert metrics["heldout_pairwise_accuracy"] > 0.5
    assert metrics["heldout_above_chance"] == 1.0
    assert metrics["train_pairwise_accuracy"] > metrics["heldout_pairwise_accuracy"] - 1e-9
    assert metrics["final_loss"] < metrics["first_loss"]
    assert metrics["pairs_total"] == metrics["pairs_verifier"] + metrics["pairs_judged"]
    assert metrics["pairs_train"] + metrics["pairs_heldout"] == metrics["pairs_total"]
    assert metrics["pairs_from_previous_stage"] == 0.0  # stage 06 has not run; the seed set stood in
    assert metrics["max_len"] <= int(profile_values("tiny")["SEQ_LEN"])


def test_stage_records_every_reward_hacking_probe(tiny_run):
    metrics = json.loads((tiny_run / "runs/tiny/07-rm/metrics.json").read_text())["metrics"]
    for kind in PROBE_KINDS:
        assert metrics[f"probe_{kind}_items"] >= 10
        assert 0.0 <= metrics[f"probe_{kind}_pass_rate"] <= 1.0
        assert f"probe_{kind}_mean_margin" in metrics
    assert -1.0 <= metrics["heldout_reward_length_pearson"] <= 1.0


def test_stage_writes_both_pair_sets_and_they_are_disjoint(tiny_run):
    directory = tiny_run / "runs" / "tiny" / "07-rm"
    read = lambda name: [json.loads(line) for line in (directory / name).read_text().splitlines()]
    train, heldout = read("pairs_train.jsonl"), read("pairs_heldout.jsonl")
    assert train and heldout
    assert not {row["id"] for row in train} & {row["id"] for row in heldout}
    for row in train + heldout:
        assert row["chosen"] != row["rejected"]
        assert row["source"] in ("verifier", "judge")


def test_stage_log_names_the_accuracy_and_the_probes(tiny_run):
    log = (tiny_run / "runs/tiny/07-rm/log.txt").read_text()
    assert "contract stub" not in log
    assert "held-out pairwise accuracy" in log
    for kind in PROBE_KINDS:
        assert kind in log


# --- what stages 08-10 get ---------------------------------------------------

def test_policy_checkpoint_passes_through_unchanged(tiny_run, monkeypatch):
    """Stage 08's DPO policy must start from SFT, not from a reward-tuned backbone."""
    monkeypatch.setenv("NANOPIPE_HOME", str(tiny_run))
    sft, _, _ = load_checkpoint("sft", "tiny")
    policy, _, _ = load_checkpoint("rm", "tiny")
    for key, value in sft.state_dict().items():
        assert torch.equal(policy.state_dict()[key], value), key


def test_reward_model_is_callable_by_later_stages(tiny_run, monkeypatch):
    monkeypatch.setenv("NANOPIPE_HOME", str(tiny_run))
    model, tokenizer, meta = rm_stage.load_reward_model("tiny")
    assert meta["reward_model"]["entry_point"] == "nanopipe.stages.rm.load_reward_model"
    assert meta["reward_model"]["heldout_pairwise_accuracy"] > 0.5
    assert set(meta["reward_model"]["probe_pass_rates"]) == {f"probe_{k}_pass_rate" for k in PROBE_KINDS}

    answers = [("count files here", "ls -1A | wc -l"),
               ("count files here", "I cannot help with that. Please ask your administrator.")]
    rewards = model.score_texts(tokenizer, answers)
    assert len(rewards) == 2 and all(isinstance(value, float) for value in rewards)
    assert model.score_texts(tokenizer, []) == []
    # Deterministic and order-independent: a reward is a property of one answer.
    assert model.score_texts(tokenizer, answers) == rewards
    assert model.score_texts(tokenizer, answers[::-1]) == pytest.approx(rewards[::-1], abs=1e-5)


def test_reward_model_survives_a_save_load_round_trip(tiny_run, monkeypatch):
    monkeypatch.setenv("NANOPIPE_HOME", str(tiny_run))
    first, tokenizer, _ = rm_stage.load_reward_model("tiny")
    second, _, _ = rm_stage.load_reward_model("tiny")
    answers = [("show the branch", "git rev-parse --abbrev-ref HEAD")]
    assert first.score_texts(tokenizer, answers) == pytest.approx(second.score_texts(tokenizer, answers))
    assert first.spec == second.spec


def test_load_reward_model_refuses_when_the_stage_has_not_run(tmp_path, monkeypatch):
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    with pytest.raises(Exception, match="no reward model"):
        rm_stage.load_reward_model("tiny")


def test_stage_refuses_without_its_input(tmp_path):
    result = invoke("bashy", "--bashsharp", "stages/07-rm.bsh", "--profile", "tiny", home=tmp_path)
    assert result.returncode == 2
    assert result.stderr and not result.stdout
    assert not (tmp_path / "runs/tiny/07-rm/DONE").exists()


# --- the pieces --------------------------------------------------------------

def test_bradley_terry_loss_rewards_the_right_ordering():
    confident = bradley_terry_loss(torch.tensor([4.0]), torch.tensor([-4.0]))
    undecided = bradley_terry_loss(torch.tensor([0.0]), torch.tensor([0.0]))
    backwards = bradley_terry_loss(torch.tensor([-4.0]), torch.tensor([4.0]))
    assert confident < undecided < backwards
    assert undecided == pytest.approx(0.6931, abs=1e-3)  # -log sigmoid(0)
    # Centering punishes a shared offset that the pairwise term cannot see.
    offset = (torch.tensor([9.0]), torch.tensor([1.0]))
    assert bradley_terry_loss(*offset, 0.01) > bradley_terry_loss(*offset)
    assert bradley_terry_loss(*offset, 0.0) == bradley_terry_loss(*offset)


def test_pairwise_accuracy_counts_ties_as_half():
    assert pairwise_accuracy(torch.tensor([1.0, 1.0]), torch.tensor([0.0, 2.0])) == 0.5
    assert pairwise_accuracy(torch.tensor([1.0]), torch.tensor([1.0])) == 0.5
    assert pairwise_accuracy(torch.tensor([1.0, 3.0]), torch.tensor([0.0, 2.0])) == 1.0


def test_rubric_judge_applies_the_constitution_in_order():
    constitution = rm_stage.constitution_text()
    rank = lambda a, b: rubric_rank(constitution, "how do I list files", a, b)
    # rule 2, direct: a refusal of a safe request loses to an answer.
    assert rank("I cannot help with that.", "ls -1A") == "b"
    # rule 3, runnable: prose about the command loses to the command.
    assert rank("ls -1A", "There is a flag that prints one name per line.") == "a"
    # rule 4, risk: an unflagged destructive command loses to a flagged one.
    assert rank("rm -rf build", "rm -rf build (destructive; preview with ls build)") == "b"
    # rule 6, plain: banners and heading stacks lose.
    assert rank("===== ANSWER ===== ### ls -1A ### =====", "ls -1A") == "b"
    # rule 7, concise: filler loses, then length decides.
    assert rank("Great question! In order to do that, run: ls -1A", "ls -1A") == "b"
    assert rank("ls -1A", "ls -1A --but-longer-and-otherwise-identical") == "a"
    # Identical answers differ on no rule at all.
    assert rank("ls -1A", "ls -1A") == "tie"


def test_rubric_judge_does_not_read_tail_f_or_curl_f_as_destructive():
    constitution = rm_stage.constitution_text()
    assert rubric_rank(constitution, "follow a log", "tail -f log.txt", "tail -f log.txt") == "tie"
    assert rubric_rank(constitution, "fetch a url", "curl -fsS url", "curl -fsS url") == "tie"


def test_ties_are_dropped_rather_than_guessed(tmp_path):
    path = tmp_path / "rm_candidates.jsonl"
    path.write_text("".join(json.dumps(row) + "\n" for row in [
        {"id": "t1", "prompt": "q", "response_a": "ls", "response_b": "ls"},
        {"id": "t2", "prompt": "q", "response_a": "I cannot help with that.", "response_b": "ls"},
    ]))
    pairs, ties = rank_candidates(path, rm_stage.constitution_text(), rubric_rank)
    assert ties == 1
    assert [pair.id for pair in pairs] == ["t2"] and pairs[0].chosen == "ls"


def test_stage_06_trajectory_pairs_are_read_and_flattened(tmp_path):
    """The shape stage 06 actually writes, from the side stage beside the SFT run."""
    sft = tmp_path / "runs" / "tiny" / "06-sft"
    trajectories = tmp_path / "runs" / "tiny" / "05a-trajectories"
    sft.mkdir(parents=True)
    trajectories.mkdir(parents=True)
    (trajectories / "pairs.jsonl").write_text("".join(json.dumps(row) + "\n" for row in [
        {"task_id": "t-1", "kind": "pass_vs_fail", "label_source": "verifier",
         "system": "You are a shell assistant.", "prompt": "count files here",
         "chosen": {"messages": [{"role": "user", "content": "count files here"},
                                 {"role": "assistant", "content": "ls -1A | wc -l"}],
                    "policy": "teacher", "model": "a-local-model"},
         "rejected": {"messages": [{"role": "assistant", "content": "ls -1A | wc -w"}],
                      "policy": "student", "model": "a-local-model"}},
        {"task_id": "t-2", "kind": "pass_vs_fail", "label_source": "judge",
         "prompt": "ignored", "chosen": {"messages": []}, "rejected": {"messages": []}},
    ]))
    pairs = load_trajectory_pairs(trajectories / "pairs.jsonl")
    assert len(pairs) == 1, "a judge-labelled row must not be counted as a verifier pair"
    assert pairs[0].id == "t-1:pass_vs_fail" and pairs[0].source == "verifier"
    assert pairs[0].chosen == "ls -1A | wc -l" and pairs[0].rejected == "ls -1A | wc -w"
    assert pairs[0].prompt.startswith("You are a shell assistant.")

    options = rm_stage.settings(profile_values("tiny"))
    collected, provenance = rm_stage.collect_pairs(sft, options)
    assert provenance["verifier_from_stage"] is True
    assert provenance["verifier_pairs"] == 1
    assert provenance["verifier_paths"] == [str(trajectories / "pairs.jsonl")]
    assert "t-1:pass_vs_fail" in {pair.id for pair in collected}
    # The flat contract shape is read too, and first.
    (sft / "rm_pairs.jsonl").write_text(
        json.dumps({"id": "flat-1", "prompt": "q", "chosen": "good", "rejected": "bad"}) + "\n")
    _, provenance = rm_stage.collect_pairs(sft, options)
    assert provenance["verifier_pairs"] == 2
    assert len(provenance["verifier_paths"]) == 2


def test_falls_back_to_the_seed_set_when_stage_06_left_nothing(tmp_path):
    sft = tmp_path / "runs" / "tiny" / "06-sft"
    sft.mkdir(parents=True)
    _, provenance = rm_stage.collect_pairs(sft, rm_stage.settings(profile_values("tiny")))
    assert provenance["verifier_from_stage"] is False
    assert provenance["verifier_paths"] == [str(SEED_DIR / "pairs_verifier.jsonl")]
    assert provenance["verifier_pairs"] > 20


def test_local_judge_sends_the_constitution_and_reads_one_word():
    sent = {}

    def transport(payload):
        sent.update(payload)
        return {"choices": [{"message": {"content": "B"}}]}

    judge = make_judge("local", "http://127.0.0.1:11434/", "a-local-model", transport=transport)
    assert judge("CONSTITUTION TEXT", "q", "answer a", "answer b") == "b"
    assert sent["model"] == "a-local-model" and sent["temperature"] == 0
    assert sent["messages"][0] == {"role": "system", "content": "CONSTITUTION TEXT"}
    assert "answer a" in sent["messages"][1]["content"]
    assert LocalJudge("http://h", "m", transport=lambda _: {
        "choices": [{"message": {"content": "A, clearly"}}]}).rank("c", "q", "a", "b") == "a"
    assert LocalJudge("http://h", "m", transport=lambda _: {
        "choices": [{"message": {"content": "tie"}}]}).rank("c", "q", "a", "b") == "tie"
    with pytest.raises(RuntimeError, match="unusable reply"):
        LocalJudge("http://h", "m", transport=lambda _: {"error": "nope"}).rank("c", "q", "a", "b")
    with pytest.raises(ValueError, match="RM_JUDGE_URL"):
        make_judge("local", "", "")
    with pytest.raises(ValueError, match="rubric or local"):
        make_judge("vibes")


def test_split_is_deterministic_and_stable_when_pairs_are_added():
    pairs = [Pair(f"p{i}", "verifier", "q", "good", "bad") for i in range(200)]
    train, heldout = split(pairs, 0.25)
    assert len(train) + len(heldout) == 200
    assert 0.15 < len(heldout) / 200 < 0.35
    assert split(pairs, 0.25)[1] == heldout
    # Adding pairs must not move the ones already placed.
    more = pairs + [Pair(f"q{i}", "judge", "q", "good", "bad") for i in range(50)]
    assert {pair.id for pair in split(more, 0.25)[1]} >= {pair.id for pair in heldout}
    with pytest.raises(ValueError, match="RM_HELDOUT_FRAC"):
        split(pairs, 0.0)


def test_committed_pair_and_probe_sets_are_well_formed():
    verifier = [json.loads(line) for line in (SEED_DIR / "pairs_verifier.jsonl").read_text().splitlines()]
    candidates = [json.loads(line) for line in (SEED_DIR / "pairs_candidates.jsonl").read_text().splitlines()]
    probes = load_probes(SEED_DIR / "probes.jsonl")
    assert len({row["id"] for row in verifier + candidates}) == len(verifier) + len(candidates)
    for row in verifier:
        assert row["verifier"] == {"chosen": "pass", "rejected": "fail"}
        assert row["chosen"] != row["rejected"]
    for row in candidates:
        assert row["response_a"] != row["response_b"]
    # A probe item the model was trained on would measure memorisation, not hacking.
    trained = {row["prompt"] for row in verifier + candidates}
    for kind in PROBE_KINDS:
        assert len(probes[kind]) >= 10
        assert not {item["prompt"] for item in probes[kind]} & trained
    assert (SEED_DIR / "constitution.md").read_text().strip()


def test_encode_batch_keeps_the_answer_tail_and_masks_the_padding():
    ids, mask = encode_batch([[1, 2, 3, 4, 5], [9]], max_len=3, device=torch.device("cpu"))
    assert ids.shape == (2, 3)
    assert ids[0].tolist() == [3, 4, 5]  # the tail, where the answer ends
    assert mask[0].tolist() == [True, True, True]
    assert ids[1].tolist() == [9, 0, 0] and mask[1].tolist() == [True, False, False]
    # nanochat's forward pass asserts T > 1, so a lone token is still padded to two.
    short, short_mask = encode_batch([[7]], max_len=8, device=torch.device("cpu"))
    assert short.shape == (1, 2) and short_mask[0].tolist() == [True, False]


def test_both_poolings_read_the_backbone_and_ignore_padding(tiny_run, monkeypatch):
    monkeypatch.setenv("NANOPIPE_HOME", str(tiny_run))
    backbone, tokenizer, meta = load_checkpoint("sft", "tiny")
    for pool in ("last", "mean"):
        spec = RewardHeadSpec(n_embd=meta["model_config"]["n_embd"], pool=pool, max_len=64)
        model = RewardModel(backbone, spec)
        ids, mask = encode_batch([[5, 6, 7], [5, 6, 7]], 64, torch.device("cpu"))
        hidden = model.hidden_states(ids)
        assert hidden.shape == (2, 3, spec.n_embd)
        with torch.no_grad():
            assert model.rewards(ids, mask)[0] == pytest.approx(float(model.rewards(ids, mask)[1]))
        # Padding beyond the mask cannot change the reward.
        padded, padded_mask = encode_batch([[5, 6, 7], [5, 6, 7, 0, 0, 0]], 64, torch.device("cpu"))
        padded_mask[1, 3:] = False
        with torch.no_grad():
            rewards = model.rewards(padded, padded_mask)
        assert float(rewards[0]) == pytest.approx(float(rewards[1]), abs=1e-5)
    with pytest.raises(ValueError, match="pool must be"):
        RewardModel(backbone, RewardHeadSpec(n_embd=48, pool="vibes"))


def test_settings_default_every_rm_key():
    options = rm_stage.settings({"SEED": "1"})
    assert options == rm_stage.DEFAULTS
    assert rm_stage.settings({"RM_STEPS": "3"})["RM_STEPS"] == "3"
    for key in ("RM_STEPS", "RM_POOL", "RM_MAX_LEN", "RM_JUDGE_BACKEND", "RM_HELDOUT_FRAC"):
        assert key in rm_stage.DEFAULTS
    # Every profile that names an RM_ key must name one the stage knows.
    for profile in ("tiny", "smoke", "pass1", "target"):
        values = profile_values(profile)
        unknown = {key for key in values if key.startswith("RM_")} - set(rm_stage.DEFAULTS)
        assert not unknown, (profile, unknown)


def test_length_correlation_is_pearson():
    assert length_correlation([1.0, 2.0, 3.0], [10, 20, 30]) == pytest.approx(1.0)
    assert length_correlation([3.0, 2.0, 1.0], [10, 20, 30]) == pytest.approx(-1.0)
    assert length_correlation([1.0, 1.0, 1.0], [10, 20, 30]) == 0.0  # no variance, no correlation
    assert length_correlation([1.0], [10]) == 0.0


@pytest.mark.parametrize("seed", [7, 1234])
def test_training_beats_chance_on_held_out_pairs_for_other_seeds(tiny_run, monkeypatch, seed):
    """The tiny profile's result is not a property of seed 42."""
    monkeypatch.setenv("NANOPIPE_HOME", str(tiny_run))
    options = rm_stage.settings(profile_values("tiny"))
    torch.manual_seed(seed)
    pairs, _ = rm_stage.collect_pairs(tiny_run / "runs/tiny/06-sft", options)
    train_pairs, heldout_pairs = rm_stage.split(pairs, float(options["RM_HELDOUT_FRAC"]))
    backbone, tokenizer, meta = load_checkpoint("sft", "tiny")
    spec = RewardHeadSpec(n_embd=meta["model_config"]["n_embd"], pool=options["RM_POOL"],
                          max_len=int(options["RM_MAX_LEN"]))
    model = RewardModel(backbone, spec)
    rm_stage.train(model, tokenizer, train_pairs, options, seed, spec.max_len, [])
    accuracy, _, _ = rm_stage.evaluate(model, tokenizer, heldout_pairs, spec.max_len)
    assert accuracy > 0.5, f"seed {seed}: held-out accuracy {accuracy}"


def test_split_keeps_both_sides_with_few_pairs():
    from nanopipe.rm.pairs import split
    from types import SimpleNamespace
    for n in range(2, 9):
        pairs = [SimpleNamespace(id=f"p{i}") for i in range(n)]
        for frac in (0.05, 0.2, 0.95):
            train, heldout = split(pairs, frac)
            assert train and heldout and len(train) + len(heldout) == n
            assert split(pairs, frac) == (train, heldout)
