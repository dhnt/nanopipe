"""Publish local feedback as immutable, profile-specific generations."""
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from filelock import FileLock

from .core import ROOT, UsageError, home, profile_values, stage_dir
from .data.minhash import MinHash
from .data.sources import PERMITTED
from .eval.tasks import load_set, normalize, verify_manifest

_PII = re.compile(r"[\w.+-]+@[\w.-]+\.\w+|(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)"
                  r"|(?<!\d)(?:\+?\d[ .()\-]*){9,14}\d(?!\d)")
_LICENCES = {name.lower(): name for name in PERMITTED}


def _root(profile):
    if not re.fullmatch(r"[\w-]+", profile):
        raise UsageError("invalid ingest profile")
    return home() / "ingest" / profile


def generations(profile):
    return sorted(int(p.name) for p in _root(profile).glob("[0-9]*")
                  if p.name.isdecimal() and (p / "manifest.json").is_file())


def rows(profile, generation):
    directory = _root(profile) / f"{generation:08d}"
    manifest = json.loads((directory / "manifest.json").read_bytes())
    raw = (directory / "rows.jsonl").read_bytes()
    if manifest["generation"] != generation or hashlib.sha256(raw).hexdigest() != manifest["sha256"]:
        raise UsageError(f"invalid ingest shard for generation {generation}")
    return [json.loads(line) for line in raw.splitlines()]


def _eval_texts(profile, values):
    for name in verify_manifest()["sets"]:
        for case in load_set(name, "heldout"):
            yield case["prompt"]
            yield case["solution"]
    extra = stage_dir("eval", profile) / "decontamination.json"
    if extra.is_file():
        yield from json.loads(extra.read_bytes())["texts"]
    if profile == "tiny":
        path = ROOT / "data/sft/tiny_domain_eval.jsonl"
        samples = json.loads((ROOT / "src/nanopipe/eval/samples.json").read_bytes())
        for suite in samples.values():
            for case in suite:
                for key in ("query", "question", "prompt", "text", "solution"):
                    if key in case:
                        yield case[key]
    elif values.get("SFT_DOMAIN_EVAL"):
        path = Path(values["SFT_DOMAIN_EVAL"].format(repo=ROOT, home=home(), profile=profile))
    else:
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            for message in json.loads(line)["messages"]:
                if message["role"] == "user":
                    yield message["content"]


def _text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("invalid")
    return value


def _row(raw, provenance):
    if not isinstance(raw, dict):
        raise ValueError("invalid")
    licence = _LICENCES.get(str(raw.get("licence", raw.get("license"))).lower())
    if not licence:
        raise ValueError("licence")
    split = raw.get("split", "train")
    if split not in ("heldout", "train"):
        raise ValueError("invalid")
    provenance.update(licence=licence, source=_text(raw.get("source", provenance["file"])))
    row = dict(licence=licence, provenance=provenance, split=split,
               label_source=_text(raw.get("label_source", "unspecified")))
    if "chosen" in raw or "rejected" in raw:
        row.update(chosen=_text(raw.get("chosen")), rejected=_text(raw.get("rejected")))
        if row["chosen"] == row["rejected"] or "messages" in raw:
            raise ValueError("invalid")
    if "messages" in raw:
        messages = raw["messages"]
        if not isinstance(messages, list) or not messages:
            raise ValueError("invalid")
        clean = []
        for i, msg in enumerate(messages):
            if not isinstance(msg, dict):
                raise ValueError("invalid")
            role = msg.get("role")
            expected = "assistant" if clean and clean[-1]["role"] == "user" else "user"
            if not (i == 0 and role == "system") and role != expected:
                raise ValueError("invalid")
            clean.append(dict(role=role, content=_text(msg.get("content"))))
        if clean[-1]["role"] != "assistant":
            raise ValueError("invalid")
        row.update(messages=clean, prompt=clean[-2]["content"])
    else:
        row["prompt"] = _text(raw.get("prompt"))
        row["messages"] = [dict(role="user", content=row["prompt"]),
                           dict(role="assistant", content=_text(row.get("chosen", raw.get("answer"))))]
    values = [m["content"] for m in row["messages"]]
    values.extend((row.get("rejected", ""), provenance["file"], provenance["source"], row["label_source"]))
    if any(_PII.search(value) for value in values):
        raise ValueError("pii")
    for value in values:
        value.encode("utf-8")  # refuse unpaired surrogates before indexing the prompt
    return row


def _words(prompt):
    return re.findall(r"\w+", normalize(prompt)) or [normalize(prompt)]


def ingest(profile: str, inbox: Path) -> dict:
    """Accept a batch in sorted file order. Publish by one directory rename."""
    root = _root(profile)
    values = profile_values(profile)
    inbox = Path(inbox)
    if not inbox.is_dir():
        raise UsageError(f"missing inbox directory: {inbox}")
    root.mkdir(parents=True, exist_ok=True)
    with FileLock(root / ".ingest.lock"), TemporaryDirectory(dir=root) as temp:
        index = MinHash(int(values["SEED"]))
        evaluation = {normalize(text) for text in _eval_texts(profile, values) if text.strip()}
        for text in sorted(evaluation):
            index.duplicate(_words(text))
        history = generations(profile)
        seen = set()
        for number in history:
            for row in rows(profile, number):
                seen.add(row["provenance"]["sha256"])
                index.duplicate(_words(row["prompt"]))

        shard = Path(temp) / "rows.jsonl"
        digest = hashlib.sha256()
        accepted = heldout = 0
        reasons = Counter()
        rejected = []
        with shard.open("wb") as output:
            for path in sorted(inbox.glob("*.jsonl")):
                if not path.is_file() or path.is_symlink():
                    continue
                with path.open("rb") as stream:
                    for line, data in enumerate(stream, 1):
                        key = hashlib.sha256(data.strip()).hexdigest()
                        if not data.strip() or key in seen:
                            continue
                        try:
                            row = _row(json.loads(data), dict(file=path.name, line=line, sha256=key))
                            contents = [m["content"] for m in row["messages"]] + [row.get("rejected", "")]
                            if any(normalize(text) in evaluation for text in contents):
                                raise ValueError("eval")
                            if index.duplicate(_words(row["prompt"])):
                                raise ValueError("duplicate")
                        except ValueError as exc:
                            reason = str(exc) if str(exc) in ("licence", "pii", "eval", "duplicate") else "invalid"
                            reasons[reason] += 1
                            rejected.append(dict(line=line, sha256=key, reason=reason))
                            continue
                        encoded = (json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n").encode()
                        output.write(encoded)
                        digest.update(encoded)
                        seen.add(key)
                        accepted += 1
                        heldout += row["split"] == "heldout"
        if rejected:
            log = Path(temp) / "rejections.json"
            log.write_text(json.dumps(rejected) + "\n", encoding="utf-8")
            target = root / f"rejections-{hashlib.sha256(log.read_bytes()).hexdigest()}.json"
            if not target.exists():
                log.rename(target)
        generation = (history[-1] if history else 0) + 1 if accepted else None
        report = dict(generation=generation, accepted=accepted, heldout=heldout,
                      rejected=len(rejected), reasons=dict(reasons))
        if accepted:
            manifest = dict(report, sha256=digest.hexdigest(), shard="rows.jsonl")
            (Path(temp) / "manifest.json").write_text(json.dumps(manifest) + "\n", encoding="utf-8")
            Path(temp).rename(root / f"{generation:08d}")
        return report
