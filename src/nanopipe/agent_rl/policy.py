"""Policies: the model (through nanochat's Engine) and scripted replies for tests."""
from __future__ import annotations


class ModelPolicy:
    def __init__(self, engine, temperature: float = 1.0, top_k: int = 50, seed: int = 0):
        self.engine = engine
        self.temperature = temperature
        self.top_k = top_k
        self.seed = seed
        self.calls = 0

    def reset(self) -> None:
        pass

    def act(self, ids, max_new_tokens):
        self.calls += 1
        seqs, masks = self.engine.generate_batch(ids, num_samples=1, max_tokens=max_new_tokens,
                                                 temperature=self.temperature, top_k=self.top_k or None,
                                                 seed=(self.seed * 1_000_003 + self.calls) & 0x7FFFFFFF)
        return seqs[0][len(ids):], masks[0][len(ids):]


class ScriptedPolicy:
    """Replays fixed replies; each reset() moves to the next script (cycling)."""

    def __init__(self, tokenizer, scripts: list[list[str]]):
        self.tokenizer = tokenizer
        self.scripts = scripts
        self.episode = -1
        self.turn = 0

    def reset(self) -> None:
        self.episode += 1
        self.turn = 0

    def act(self, ids, max_new_tokens):
        script = self.scripts[self.episode % len(self.scripts)]
        reply = script[self.turn] if self.turn < len(script) else "DONE"
        self.turn += 1
        tokens = self.tokenizer.encode(reply)[:max_new_tokens]
        return tokens, [1] * len(tokens)


def solution_script(task) -> list[str]:
    return [f"$ {command}" for command in task.solution] + ["DONE"]
