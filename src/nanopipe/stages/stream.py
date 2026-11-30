"""Bounded, manifest-ordered training readers with restartable cursors."""
from __future__ import annotations

import json

import pyarrow.parquet as pq
import torch

from nanopipe.core import UsageError, data_dir


class TextStream:
    """Keep one parquet row in memory; skip whole row groups when restoring."""

    def __init__(self, profile, state=None, start=0, stop=None):
        self.directory = data_dir(profile)
        self.shards = json.loads((self.directory / "manifest.json").read_text()).get("shards", [])
        if not self.shards:
            raise UsageError("training: data manifest has no shards")
        self.counts = []
        for name in self.shards:
            with pq.ParquetFile(self.directory / name) as file:
                self.counts.append(file.metadata.num_rows)
        self.start, self.stop = start, sum(self.counts) if stop is None else stop
        if not 0 <= self.start < self.stop <= sum(self.counts):
            raise UsageError("training: no text rows")
        self.position = self.start
        self.epochs = 0
        if state is not None:
            self.position, self.epochs = state["position"], state["epochs"]
        self._rows = None

    def state_dict(self):
        return {"position": self.position, "epochs": self.epochs}

    def _iterate(self):
        base = 0
        for name, count in zip(self.shards, self.counts):
            if base + count <= self.position:
                base += count
                continue
            with pq.ParquetFile(self.directory / name) as file:
                row = base
                for group in range(file.num_row_groups):
                    size = file.metadata.row_group(group).num_rows
                    if row + size <= self.position:
                        row += size
                        continue
                    for batch in file.iter_batches(batch_size=1, row_groups=[group], columns=["text"]):
                        if row >= self.stop:
                            return
                        if row >= self.position:
                            yield batch.column(0)[0].as_py()
                        row += 1
            base += count

    def next(self):
        if self.position == self.stop:
            self.position = self.start
            self.epochs += 1
            self._rows = None
        if self._rows is None:
            self._rows = self._iterate()
        value = next(self._rows)
        self.position += 1
        return value or ""


class TokenStream:
    """One encoded document plus one batch; no corpus-sized token window.

    Adjacent windows share their boundary token (as target then input).
    The serialized remainder is at most one encoded document, and avoids
    retokenizing or replaying prior shards on resume.
    """

    def __init__(self, texts, encode, state=None):
        self.texts, self.encode = texts, encode
        self.ids, self.mask = [], []
        self.offset = 0
        self.lookahead = None
        if state:
            self.ids, self.mask = state["ids"], state["mask"]
            self.offset, self.lookahead = state["offset"], state["lookahead"]

    def state_dict(self):
        return {"texts": self.texts.state_dict(), "ids": self.ids, "mask": self.mask,
                "offset": self.offset, "lookahead": self.lookahead}

    def segment(self, limit):
        empty = 0
        while self.offset >= len(self.ids):
            self.ids, mask = self.encode(self.texts.next())
            self.mask = [1] * len(self.ids) if mask is None else mask
            self.offset = 0
            empty += 1
            if empty > self.texts.stop - self.texts.start:
                raise UsageError("training: no encoded tokens")
        end = min(len(self.ids), self.offset + limit)
        ids, mask = self.ids[self.offset:end], self.mask[self.offset:end]
        self.offset = end
        return ids, mask

    def document_window(self, limit):
        """A single-document LM window of at least three tokens; retain its boundary for the next window.

        A training forward needs at least two input positions (nanochat asserts T > 1), so a window is never
        shorter than three tokens. When the next window would be a two-token tail, this window gives up its last
        token so the tail has three; every token is still an input or target exactly as often as before. Only a
        window already at three tokens cannot shrink: then the tail reaches back one token. A document of fewer
        than three tokens has no training window and is passed over.
        """
        for _ in range(self.texts.stop - self.texts.start + 1):
            start = self.offset
            ids, mask = self.segment(limit)
            if self.offset < len(self.ids) and len(self.ids) - self.offset == 1 and len(ids) >= 4:
                ids, mask = ids[:-1], mask[:-1]
                self.offset -= 1
            if len(ids) == 2 and start > 0:
                ids, mask = self.ids[start - 1:self.offset], self.mask[start - 1:self.offset]
            if len(ids) < 3:
                continue
            if self.offset < len(self.ids):
                self.offset -= 1
            return ids, mask
        raise UsageError("training: no document has three tokens")

    def batch(self, seq_len, batch_size, device="cpu"):
        needed = seq_len * batch_size + 1
        pairs = [] if self.lookahead is None else [self.lookahead]
        while len(pairs) < needed:
            ids, mask = self.segment(needed - len(pairs))
            pairs.extend(zip(ids, mask))
        self.lookahead = pairs[-1]
        ids = torch.tensor([p[0] for p in pairs], dtype=torch.long, device=device)
        mask = torch.tensor([p[1] for p in pairs[1:]], dtype=torch.bool, device=device)
        x = ids[:-1].reshape(batch_size, seq_len).clone()
        y = ids[1:].clone()
        y[~mask] = -1
        return x, y.reshape(batch_size, seq_len)
