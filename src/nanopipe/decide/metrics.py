"""Scores for typed decisions: accuracy, Brier, ECE, NLL, the constant baseline, and the per-key temperature fit.

Every function takes plain Python lists, so the numbers can be checked by hand:
`probabilities` is one list of option probabilities per row and `labels` the
index of the right option in each list.
"""
from __future__ import annotations

import math

ECE_BINS = 15
# Temperatures searched by `fit_temperature`: a log grid from 0.05 to 20, plus 1.0,
# so the fitted NLL is never above the uncalibrated one.
TEMPERATURE_GRID = sorted({1.0, *(math.exp(math.log(0.05) + i * (math.log(20.0) - math.log(0.05)) / 239)
                                  for i in range(240))})


def argmax(values) -> int:
    return max(range(len(values)), key=lambda i: values[i])


def softmax(logits, temperature: float = 1.0) -> list[float]:
    scaled = [value / temperature for value in logits]
    top = max(scaled)
    exps = [math.exp(value - top) for value in scaled]
    total = sum(exps)
    return [value / total for value in exps]


def accuracy(probabilities, labels) -> float:
    if not labels:
        return 0.0
    return sum(argmax(p) == y for p, y in zip(probabilities, labels)) / len(labels)


def brier(probabilities, labels) -> float:
    """Multi-class Brier score: the mean over rows of sum_i (p_i - y_i)^2 (0 best, 2 worst)."""
    if not labels:
        return 0.0
    return sum(sum((q - (1.0 if i == y else 0.0)) ** 2 for i, q in enumerate(p))
               for p, y in zip(probabilities, labels)) / len(labels)


def ece(probabilities, labels, bins: int = ECE_BINS) -> float:
    """Expected calibration error on the top probability, `bins` equal-width bins over (0, 1].

    Bin k holds confidences in (k/bins, (k+1)/bins]; ECE = sum_k n_k/N * |accuracy_k - confidence_k|.
    """
    if not labels:
        return 0.0
    totals = [[0, 0.0, 0.0] for _ in range(bins)]  # count, sum of confidence, sum of correct
    for p, y in zip(probabilities, labels):
        top = argmax(p)
        confidence = p[top]
        k = min(bins - 1, max(0, math.ceil(confidence * bins) - 1))
        totals[k][0] += 1
        totals[k][1] += confidence
        totals[k][2] += 1.0 if top == y else 0.0
    n = len(labels)
    return sum(abs(correct - conf) / n for count, conf, correct in totals if count)


def nll(probabilities, labels) -> float:
    if not labels:
        return 0.0
    return -sum(math.log(max(p[y], 1e-12)) for p, y in zip(probabilities, labels)) / len(labels)


def fit_temperature(logits, labels) -> float:
    """The temperature on TEMPERATURE_GRID that minimizes NLL of softmax(logits / T); 1.0 with no rows."""
    if not labels:
        return 1.0
    return min(TEMPERATURE_GRID, key=lambda t: (nll([softmax(row, t) for row in logits], labels), abs(math.log(t))))


def flips(original, reversed_choice) -> int:
    """Rows whose chosen option changes when the options are shown in reverse order.

    `original[i]` is the chosen index in the original order, `reversed_choice[i]` the chosen
    index in the reversed list (mapped back as n - 1 - index by the caller)."""
    return sum(a != b for a, b in zip(original, reversed_choice))


def baseline_accuracy(labels) -> float:
    """Accuracy of the best constant answer on these rows: always the most frequent label index."""
    if not labels:
        return 0.0
    return max(labels.count(y) for y in set(labels)) / len(labels)


def p_spread(probabilities) -> float:
    """Population standard deviation, across rows, of the probability given to option 0.

    About 0 when the model gives every row the same distribution, whatever the input."""
    if not probabilities:
        return 0.0
    first = [p[0] for p in probabilities]
    mean = sum(first) / len(first)
    return math.sqrt(sum((q - mean) ** 2 for q in first) / len(first))


def constant_predictor(probabilities) -> bool:
    """True when there are at least two rows and every row gets the same chosen option."""
    return len(probabilities) >= 2 and len({argmax(p) for p in probabilities}) == 1


def summary(probabilities, labels) -> dict[str, float]:
    return {"rows": len(labels), "accuracy": accuracy(probabilities, labels), "brier": brier(probabilities, labels),
            "ece": ece(probabilities, labels), "nll": nll(probabilities, labels),
            "baseline_accuracy": baseline_accuracy(labels), "p_spread": p_spread(probabilities),
            "constant_predictor": constant_predictor(probabilities)}
