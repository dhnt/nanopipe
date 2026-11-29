"""Stage 02: train nanochat rustbpe and measure held-out UTF-8 bytes per token."""
import io
import random
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from nanopipe.core import UsageError, tokenizer_dir
from nanopipe.data.sources import parquet_rows, shard_paths
from nanopipe.source import ensure_source


def run_stage(*, profile, seed, device, input_path, values, metrics):
    ensure_source()
    from nanochat.tokenizer import RustBPETokenizer
    rng = random.Random(seed)
    limit = int(values.get("TOKENIZER_SAMPLE_ROWS", 8192))
    # The S1 tiny GPT fixture has 407 entries, including special tokens.
    vocab = int(values.get("TOKENIZER_VOCAB", 407 if profile == "tiny" else 32768))
    if limit < 2 or (profile != "tiny" and not 32768 <= vocab <= 65536):
        raise UsageError("invalid tokenizer sample or vocabulary size")
    sample = []
    count = 0
    for shard in shard_paths(input_path):
        for row in parquet_rows(shard, ["text"]):
            text = row.get("text")
            if not isinstance(text, str) or not text:
                raise UsageError("invalid tokenizer input text")
            count += 1
            if count <= limit:
                sample.append(text)
            else:
                index = rng.randrange(count)
                if index < limit:
                    sample[index] = text
    rng.shuffle(sample)
    # Identical documents can occur in the independently installed S1 fixture.
    sample = list(dict.fromkeys(sample))
    if len(sample) < 2:
        raise UsageError("need at least two distinct documents for compression evaluation")
    split = max(1, len(sample) // 10)
    evaluation, training = sample[:split], sample[split:]
    tok = RustBPETokenizer.train_from_iterator(iter(training), vocab)
    actual = tok.get_vocab_size()
    if profile != "tiny" and actual < 32768:
        raise UsageError("sample exhausted before reaching the 32k minimum vocabulary")
    # Rust hash maps may iterate in different orders. Save ranks in merge order.
    tok.enc._mergeable_ranks = dict(sorted(tok.enc._mergeable_ranks.items(), key=lambda item: item[1]))
    tokens = sum(len(tok.encode(text)) for text in evaluation)
    size = sum(len(text.encode()) for text in evaluation)
    directory = tokenizer_dir(profile)
    directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory) as temp:
        with redirect_stdout(io.StringIO()):
            tok.save(temp)
        (Path(temp) / "tokenizer.pkl").replace(directory / "tokenizer.pkl")
    metrics.update(vocab_size=actual, target_vocab=vocab, input_rows=count, train_rows=len(training),
                   eval_rows=len(evaluation), eval_bytes=size, eval_tokens=tokens, bytes_per_token=size / tokens)
