"""Read pinned R0 sources, selecting only training splits and cleared code files."""
import gzip
import json
import re
import subprocess
from itertools import chain, islice, zip_longest

import pyarrow.parquet as pq

from nanopipe.core import UsageError, data_dir, home, stage_dir
from nanopipe.offline import require_online
from nanopipe.source import CODE_REPOS, ROOT, code_repo, code_repo_names

WEB = "HuggingFaceTB/smollm-corpus"
MATH = "openai/gsm8k"
CODE = "bigcode/the-stack-v2"
CODE_SMOKE = "karpathy/nanochat"  # the first cleared code repository (pinned checkout, MIT)
DOMAIN = "qiangli/bashy"
PINS = {WEB: "3ba9d605774198c5868892d7a8deda78031a781f",
        MATH: "740312add88f781978c0658806c59bc2815b9866",
        CODE: "e565caa3a78c2423bd374333a472b049eb090e47",
        DOMAIN: "5715541607b6cbed79375451c761097dabbdd926",
        CODE_SMOKE: "92d63d4e8bb4df75c3b71618f31ddde2378b2bcd"}
LICENSES = {WEB: "ODC-By-1.0", MATH: "MIT", DOMAIN: "BSD-3-Clause", CODE: "per-file", CODE_SMOKE: "MIT"}
PERMITTED = {"MIT", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0"}
for _repo, _pin, _licence in CODE_REPOS.values():  # the cleared code repositories, keyed like every source
    PINS.setdefault(_repo, _pin)
    LICENSES.setdefault(_repo, _licence)
GITHUB = {DOMAIN} | {repo for repo, _, _ in CODE_REPOS.values()}
# Cleared-repos code rows: source files only. Vendored trees are skipped because their files can carry
# a licence other than the repository's own, which is the only one R0 cleared.
CODE_SUFFIXES = {".py", ".c", ".h", ".cc", ".cpp", ".hpp", ".go", ".rs", ".sh", ".bash", ".bsh"}
CODE_SKIP_DIRS = {".git", "vendor", "vendored", "third_party", "3rdparty", "external", "node_modules"}


def parquet_rows(file, columns=None):
    for batch in pq.ParquetFile(file).iter_batches(batch_size=128, columns=columns):
        yield from batch.to_pylist()


def shard_paths(directory):
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    shards = manifest.get("shards") if isinstance(manifest, dict) else None
    if not isinstance(shards, list) or not shards:
        raise UsageError("empty or invalid data manifest")
    for name in shards:
        if not isinstance(name, str) or "/" in name or "\\" in name or not name.endswith(".parquet"):
            raise UsageError("invalid shard name")
        yield directory / name


def fixture_rows(profile):
    # The fixture installs its input at the same location as the published mix.
    # Retain its rows for subsequent runs after stage 01 replaces that manifest.
    directory = data_dir(profile)
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    snapshot = stage_dir("data", profile) / "fixture-input.json"
    if not isinstance(manifest, dict):
        raise UsageError("invalid fixture manifest")
    if manifest.get("fixture") is True:
        rows = [r.get("text") for p in shard_paths(directory) for r in parquet_rows(p, ["text"])]
        temp = snapshot.with_suffix(".tmp")
        temp.write_text(json.dumps(rows), encoding="utf-8")
        temp.replace(snapshot)
    for row in json.loads(snapshot.read_text(encoding="utf-8")):
        yield "fixture", row, {}


def hub_rows(repo, pattern, columns, license_tag):
    require_online(f"Hub training dataset {repo}/{pattern}")
    from huggingface_hub import HfApi, HfFileSystem
    info = HfApi().dataset_info(repo, revision=PINS[repo])
    if info.sha != PINS[repo] or f"license:{license_tag}" not in info.tags:
        raise UsageError(f"R0 revision or license mismatch for {repo}")
    fs = HfFileSystem()
    paths = sorted(fs.glob(f"datasets/{repo}@{PINS[repo]}/{pattern}"))
    if not paths:
        raise UsageError(f"missing pinned training split for {repo}")
    for path in paths:
        with fs.open(path, "rb") as file:
            yield from parquet_rows(file, columns)


def code_content(row):
    if "content" in row:
        return row["content"]
    blob = row["blob_id"]
    if not re.fullmatch(r"[0-9a-f]{40}", blob):
        raise UsageError("invalid Stack v2 blob ID")
    require_online(f"Stack v2 S3 blob {blob}")
    try:
        result = subprocess.run(["aws", "s3", "cp", f"s3://softwareheritage/content/{blob}", "-",
                                 "--only-show-errors"], capture_output=True, check=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        raise UsageError("Stack v2 content requires the authorized S3 client or hydrated cache") from exc
    return gzip.decompress(result.stdout).decode(row.get("src_encoding") or "utf-8")


def _web_math_rows(values, extra=0):
    web_rows, math_rows = int(values.get("DATA_WEB_ROWS", 4096)), int(values.get("DATA_MATH_ROWS", 1024))
    if extra > 0 and web_rows + math_rows > 0:  # code budget the cleared repositories cannot fill
        share = extra * web_rows // (web_rows + math_rows)
        web_rows, math_rows = web_rows + share, math_rows + extra - share
    web = hub_rows(WEB, "fineweb-edu-dedup/train-00000-of-00234.parquet", ["text"], "odc-by")
    for row in islice(web, web_rows):
        yield WEB, row["text"], {}
    math = hub_rows(MATH, "main/train-00000-of-00001.parquet", ["question", "answer"], "mit")
    for row in islice(math, math_rows):
        yield MATH, row["question"] + "\n" + row["answer"], {}


def code_epochs(values):
    """DATA_CODE_MAX_EPOCHS: how often a cleared-repos code file may appear in the mix. Unset: once, and
    DATA_CODE_ROWS is only a cap (the smoke behaviour). Set: DATA_CODE_ROWS is a budget; stage 01 repeats
    the code files up to this many passes and the unfilled remainder goes to web and math."""
    raw = values.get("DATA_CODE_MAX_EPOCHS", "")
    if not raw:
        return None
    if not raw.isdigit() or not 1 <= int(raw) <= 16:
        raise UsageError("DATA_CODE_MAX_EPOCHS must be an integer from 1 to 16")
    return int(raw)


def cleared_code_files(values):
    """(repository, pin, licence, checkout, file) for every code file, interleaved across repositories."""
    try:
        names = code_repo_names(values.get("DATA_CODE_REPOS"))
        roots = [(name, code_repo(name)) for name in names]
    except RuntimeError as exc:
        raise UsageError(f"DATA_CODE_SOURCE=cleared-repos: {exc}") from exc
    per_repo = []
    for name, root in roots:
        repo, pin, licence = CODE_REPOS[name]
        files = sorted(p for p in root.rglob("*") if p.suffix in CODE_SUFFIXES and p.is_file()
                       and not p.is_symlink() and not CODE_SKIP_DIRS & set(p.relative_to(root).parts))
        per_repo.append([(repo, pin, licence, root, p) for p in files])
    return [item for item in chain.from_iterable(zip_longest(*per_repo)) if item is not None]


def training_rows(profile, values):
    if profile == "tiny":
        yield from fixture_rows(profile)
    elif values.get("DATA_CODE_SOURCE", "stack-v2") == "cleared-repos":
        # Code rows from the pinned, licence-cleared checkouts that `nanopipe source` fetched, with
        # per-file provenance. No gated dataset and no object-store client.
        files = cleared_code_files(values)
        if not files:
            raise UsageError("DATA_CODE_SOURCE=cleared-repos needs `nanopipe source --profile <profile>` first")
        budget, epochs = int(values.get("DATA_CODE_ROWS", 2048)), code_epochs(values)
        for repo, pin, licence, root, path in islice(files, budget):
            rel = path.relative_to(root).as_posix()
            yield repo, path.read_text(errors="replace", encoding="utf-8"), {
                "repo_name": repo, "revision_id": pin, "path": rel,
                "blob_id": "git:" + rel, "licenses": [licence]}
        shortfall = max(0, budget - len(files) * epochs) if epochs else 0
        yield from _web_math_rows(values, shortfall)
    else:
        # Hydrated Stack v2 files come from the operator's approved source cache.
        cache = home() / "sources" / CODE / PINS[CODE]
        parts = sorted(cache.glob("*.parquet"))
        if parts:
            code_rows = (row for part in parts for row in parquet_rows(part))
        else:
            columns = ["detected_licenses", "gha_license_id", "repo_name", "revision_id", "path",
                       "blob_id", "src_encoding", "length_bytes"]
            code_rows = hub_rows(CODE, "data/Python/*.parquet", columns, "other")
        for row in islice(code_rows, int(values.get("DATA_CODE_ROWS", 2048))):
            licences = set(row.get("detected_licenses") or ())
            if row.get("gha_license_id"):
                licences.add(row["gha_license_id"])
            if not licences or not licences <= PERMITTED or not row.get("detected_licenses"):
                yield CODE, None, {}
                continue
            provenance = {k: row.get(k) for k in ("repo_name", "revision_id", "path", "blob_id")}
            if not all(provenance.values()):
                raise UsageError("missing Stack v2 per-file provenance")
            provenance["licenses"] = sorted(licences)
            yield CODE, code_content(row), provenance
        yield from _web_math_rows(values)
    # Reviewed, scrubbed excerpts. Only these pinned texts enter training.
    for name in ("hello.bsh", "hello_island.bsh", "quickstart.md"):
        path = ROOT / "data/data" / (name + ".txt")
        _, text = path.read_text(encoding="utf-8").split("\n", 1)  # Exclude the origin header from the corpus.
        upstream = "README.md" if name == "quickstart.md" else name
        yield DOMAIN, text, {"file": f"examples/quickstart/{upstream}"}
