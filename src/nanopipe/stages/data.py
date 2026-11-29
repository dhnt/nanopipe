"""Stage 01: filter and mix training sources, then publish a parquet manifest."""
import hashlib
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import pyarrow as pa
import pyarrow.parquet as pq

from nanopipe.core import FIXTURE_TEXT, UsageError, data_dir, stage_dir
from nanopipe.data.minhash import MinHash, windows
from nanopipe.data.sources import (CODE, DOMAIN, GITHUB, LICENSES, MATH, PINS, WEB, code_epochs,
                                   training_rows)
from nanopipe.source import ROOT


def words(text):
    return re.findall(r"\w+", text.casefold())


def heldout(profile, size):
    texts = []
    references = {}
    domain = ROOT / "data/eval"
    if (domain / "manifest.json").is_file():
        from nanopipe.eval.tasks import load_set, verify_manifest
        manifest = verify_manifest(domain)
        references["domain"] = manifest["heldout_sha256"]
        for name in manifest["sets"]:
            for row in load_set(name, "heldout", domain):
                texts.extend([row["prompt"], row["solution"]])
    elif profile != "tiny":
        raise UsageError("missing S2 domain decontamination manifest")
    path = stage_dir("eval", profile) / "decontamination.json"
    if path.is_file():
        raw = path.read_bytes()
        extra = json.loads(raw).get("texts")
        if not isinstance(extra, list) or not extra:
            raise UsageError("invalid S2 decontamination texts")
        texts.extend(extra)
        references["eval_run"] = hashlib.sha256(raw).hexdigest()
    if not texts and profile == "tiny":
        texts.append("a held out synthetic example for checking word overlap in the tiny evaluation fixture")
        references["fixture"] = hashlib.sha256(texts[0].encode()).hexdigest()
    if not texts or not all(isinstance(t, str) and t.strip() for t in texts):
        raise UsageError("invalid S2 decontamination manifest")
    index = defaultdict(set)
    for text in texts:
        tokens = words(text)
        if tokens:
            width = min(size, len(tokens))
            index[width].update(windows(tokens, width))
    return index, references


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def run_stage(*, profile, seed, device, input_path, values, metrics):
    directory = data_dir(profile)
    directory.mkdir(parents=True, exist_ok=True)
    if profile == "tiny" and not (directory / "manifest.json").is_file():
        for i, rows in enumerate((FIXTURE_TEXT[:-4], FIXTURE_TEXT[-4:])):
            pq.write_table(pa.table({"text": rows}), directory / f"shard_{i:05d}.parquet")
        (directory / "manifest.json").write_text(json.dumps({
            "shards": ["shard_00000.parquet", "shard_00001.parquet"], "fixture": True,
        }) + "\n", encoding="utf-8")
    n = int(values.get("DATA_DECONTAM_N", 13))
    if not 13 <= n <= 20:
        raise UsageError("DATA_DECONTAM_N must be between 13 and 20")
    reference, references = heldout(profile, n)
    index = MinHash(seed)
    exact = set()
    rows = []
    stats = defaultdict(Counter)
    cleared = profile != "tiny" and values.get("DATA_CODE_SOURCE", "stack-v2") == "cleared-repos"
    code_kept = []  # cleared-repos code rows that survived every filter
    digests = defaultdict(hashlib.sha256)
    for source, text, provenance in training_rows(profile, values):
        counts = stats[source]
        counts["input_rows"] += 1
        if text is None and source == CODE:
            counts["license_rejected"] += 1
            continue
        if not isinstance(text, str):
            raise UsageError("expected a text field")
        raw = text.encode()
        digests[source].update(hashlib.sha256(raw).digest())
        counts["input_bytes"] += len(raw)
        tokens = words(text)
        if not tokens or len(raw) > 256 * 1024:
            counts["quality_rejected"] += 1
            continue
        if any(any(g in forbidden for g in windows(tokens, size)) for size, forbidden in reference.items()):
            counts["decontaminated"] += 1
            continue
        key = hashlib.sha256(" ".join(tokens).encode()).digest()
        if key in exact:
            counts["exact_duplicates"] += 1
            continue
        exact.add(key)
        if index.duplicate(tokens):
            counts["near_duplicates"] += 1
            continue
        rows.append({"text": text, "source": source, "provenance": json.dumps(provenance, sort_keys=True)})
        counts["rows"] += 1
        counts["bytes"] += len(raw)
        if cleared and str(provenance.get("blob_id", "")).startswith("git:"):
            code_kept.append((source, text, provenance, len(raw)))
    required = {"fixture", DOMAIN} if profile == "tiny" else {WEB, MATH, DOMAIN} | (set() if cleared else {CODE})
    if any(not stats[s]["rows"] for s in required) or (cleared and not code_kept):
        raise UsageError("at least one source has no usable training documents")
    if cleared:
        # A small cleared corpus may fill its row budget by repetition, capped at DATA_CODE_MAX_EPOCHS
        # passes. Repeats are added after deduplication and say which pass they are.
        epochs, room = code_epochs(values) or 1, int(values.get("DATA_CODE_ROWS", 2048)) - len(code_kept)
        for epoch in range(2, epochs + 1):
            for source, text, provenance, size in code_kept[:max(0, room)]:
                rows.append({"text": text, "source": source,
                             "provenance": json.dumps(dict(provenance, epoch=epoch), sort_keys=True)})
                stats[source].update(rows=1, bytes=size, repeated_rows=1)
            room -= len(code_kept)
    random.Random(seed).shuffle(rows)
    width = min(int(values.get("DATA_SHARD_ROWS", 512)), (len(rows) + 1) // 2)
    if width < 1:
        raise UsageError("DATA_SHARD_ROWS must be positive")
    totals = sum(stats.values(), Counter())
    for key in ("input_rows", "rows", "bytes", "exact_duplicates", "near_duplicates",
                "decontaminated", "license_rejected", "quality_rejected"):
        metrics[key] = totals[key]
    if cleared:
        metrics.update(code_source="cleared-repos", code_unique_rows=len(code_kept),
                       code_repeated_rows=totals["repeated_rows"],
                       code_max_epochs=code_epochs(values) or 1)
    sources = {}
    for source, counts in stats.items():
        entry = dict(counts, revision=PINS.get(source, "fixture"),
                     input_sha256=digests[source].hexdigest())
        if source in LICENSES:
            entry["license"] = LICENSES[source]
            base = "https://github.com" if source in GITHUB else "https://huggingface.co/datasets"
            entry["url"] = f"{base}/{source}"
        sources[source] = entry
    card = {"seed": seed, "ngram_words": n, "eval_references": references,
            "sources": sources, "counts": dict(metrics)}
    with TemporaryDirectory(dir=directory.parent) as scratch:
        temp = Path(scratch)
        shards = []
        checksums = {}
        for offset in range(0, len(rows), width):
            path = temp / "part.parquet"
            pq.write_table(pa.Table.from_pylist(rows[offset:offset + width]), path)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            name = f"shard_{len(shards):05d}_{digest[:16]}.parquet"
            path.replace(temp / name)
            shards.append(name)
            checksums[name] = digest
        manifest = {"shards": shards, "sha256": checksums, "sources": card["sources"]}
        for name in shards:
            (temp / name).replace(directory / name)
        write_json(temp / "data-card.json", card)
        (temp / "data-card.json").replace(directory / "data-card.json")
        write_json(temp / "manifest.json", manifest)
        (temp / "manifest.json").replace(directory / "manifest.json")
    for path in directory.glob("shard_*.parquet"):
        if path.name not in checksums:
            path.unlink()
    metrics["shards"] = len(shards)
