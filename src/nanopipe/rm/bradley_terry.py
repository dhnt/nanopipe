"""Bradley-Terry pairwise reward loss, fenced from trl's RewardTrainer.

# Origin: https://github.com/huggingface/trl @ 7d3c60afefbf3f4599e96031ccdf6888457bf1f2 (Apache-2.0)
# Fenced from trl/trainer/reward_trainer.py (RewardTrainer.compute_loss); re-expressed
# over two reward tensors instead of a Trainer, so stage 07 keeps its own training loop.
# See NOTICE and THIRD_PARTY.md section 1.

The Bradley-Terry model says the probability that the chosen completion is
preferred is sigmoid(r_chosen - r_rejected), so the negative log likelihood of
an observed preference is -logsigmoid(r_chosen - r_rejected). The optional
centering term is trl's `center_rewards_coefficient`: the loss above is
invariant to a constant shift of every reward, and the term pins the scale so
downstream stages compare rewards across batches without re-centering.
"""
from __future__ import annotations


def bradley_terry_loss(rewards_chosen, rewards_rejected, center_rewards_coefficient: float | None = None):
    """Mean pairwise negative log likelihood over a batch of preference pairs."""
    import torch
    import torch.nn.functional as functional

    loss = -functional.logsigmoid(rewards_chosen - rewards_rejected).mean()
    if center_rewards_coefficient:
        loss = loss + center_rewards_coefficient * torch.mean((rewards_chosen + rewards_rejected) ** 2)
    return loss


def pairwise_accuracy(rewards_chosen, rewards_rejected) -> float:
    """Share of pairs the model ranks the way the preference label says. Ties count as half."""
    margin = rewards_chosen - rewards_rejected
    return float(((margin > 0).float() + 0.5 * (margin == 0).float()).mean())
