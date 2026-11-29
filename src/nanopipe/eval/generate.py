"""Greedy chat-format completion on top of nanochat's Engine."""
from __future__ import annotations


class Generator:
    def __init__(self, model, tokenizer, max_new_tokens: int):
        from nanochat.engine import Engine
        self.engine = Engine(model, tokenizer)
        self.tokenizer = tokenizer
        self.max_new = max_new_tokens
        self.seq_len = model.config.sequence_len

    def __call__(self, prompt: str) -> str:
        ids = self.tokenizer.render_for_completion(
            {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": ""}]})
        budget = max(1, self.seq_len - self.max_new)
        ids = ids[-budget:]  # keep the end of the prompt, which carries the assistant-start token
        rows, _ = self.engine.generate_batch(ids, num_samples=1, max_tokens=self.max_new, temperature=0.0)
        return self.tokenizer.decode(rows[0][len(ids):])
