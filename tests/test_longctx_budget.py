"""longctx's per-document path stays within the single-document token budget (S758 P1 CUDA OOM, 2026-11-30)."""
from nanopipe.stages.longctx import pick_windows


class Stream:
    def __init__(self, lengths):
        self.lengths, self.served = list(lengths), 0

    def document_window(self, limit):
        n = min(self.lengths.pop(0), limit)
        self.served += 1
        return list(range(n)), None


def test_long_documents_stay_within_the_budget():
    # Eight full-length windows fit the budget exactly; the old code took sixteen (twice the memory).
    stream = Stream([8193] * 40)
    picked = pick_windows(stream, batch_size=8, seq_len=8192)
    assert sum(len(ids) for ids, _ in picked) <= 8 * 8193
    assert len(picked) == 8 and stream.served == 8          # nothing fetched that was not used


def test_short_documents_still_fill_up_to_twice_the_batch():
    stream = Stream([100] * 40)
    picked = pick_windows(stream, batch_size=8, seq_len=8192)
    assert len(picked) == 16 and sum(len(ids) for ids, _ in picked) == 1600


def test_mixed_lengths_never_exceed_the_budget():
    stream = Stream([5000, 8193, 3000, 8193, 8193, 8193, 8193, 8193, 8193, 8193, 8193] * 3)
    for _ in range(3):
        picked = pick_windows(stream, batch_size=8, seq_len=8192)
        assert picked and sum(len(ids) for ids, _ in picked) <= 8 * 8193
