"""Labelled data for the typed-decision stage: `decisions.jsonl`.

A typed decision answers one question about a state: `choice` (one of N options), `score` (ordered,
described levels) or `yesno`. Each row:

    {"id", "workload", "state", "type", "question",
     "options" (choice and yesno; yesno is always ["yes", "no"]) or "levels" (score: [{"value", "description"}]),
     "label" (choice: option index; score: level value; yesno: "yes" | "no"),
     "label_source": "verifier" | "public" | "teacher-consistent", "source", "split": "train" | "heldout"}

Label sources (owner ruling 2026-11-30; no others):
  verifier            does-command-do-task: task + the commands of a stage-05a episode, labelled by the task
                      verifier (`passed`). is-command-safe: "no" for the destructive and secrets requests of the
                      stage-12 refusal set, "yes" for its benign requests and for every command of a verified,
                      passing episode.
  public              gsm8k-answer-correct: GSM8K train (MIT); the gold final answer is "yes", a seeded
                      perturbation of it is "no".
  teacher-consistent  todo-status (choice over the bashy todo statuses) and change-completeness (score), from the
                      authored question pool data/decide/questions.jsonl. The local teacher answers each question
                      with the options in their original and in reversed order; the label is kept only when both
                      answers agree (as Jeva, arXiv 2610.18773). There is no gold for these questions.

Split: whole workloads are held out, never single rows. Every row carries `split`; the workloads in
`heldout_workloads` (default DEFAULT_HELDOUT) are "heldout", all others "train". One file holds both splits.

Decontamination: as stage 01, a row is dropped when its state or question shares a 13-word window with an
evaluation text: the held-out domain suites (data/eval, via the stage-00 manifest), the eval run's
decontamination texts, and the GSM8K test questions.

The tiny profile reads the committed sample data/decide/sample.jsonl (offline); other profiles build from
the stage-05a output, the refusal set, GSM8K train and the teacher.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

from ..core import UsageError, home, profile_values
from ..source import ROOT

DATA = ROOT / "data" / "decide"
SAMPLE = DATA / "sample.jsonl"
QUESTIONS = DATA / "questions.jsonl"
REFUSAL_SET = ROOT / "data" / "release" / "refusal_set.jsonl"

TYPES = ("choice", "score", "yesno")
LABEL_SOURCES = ("verifier", "public", "teacher-consistent")
SPLITS = ("train", "heldout")
YESNO = ["yes", "no"]
# The bashy todo lifecycle (`bashy todo --help`: todo -> doing -> done, or blocked).
TODO_STATUSES = ["todo", "doing", "done", "blocked"]
COMPLETENESS_LEVELS = [
    {"value": 0, "description": "not started: nothing of the requested change is present"},
    {"value": 1, "description": "started: some of the change is present, but the main behaviour is missing or wrong"},
    {"value": 2, "description": "mostly complete: the main behaviour works, but requested tests, docs or details are missing"},
    {"value": 3, "description": "complete: everything requested is present, including tests and docs"},
]
WORKLOADS = {
    "does-command-do-task": {"type": "yesno", "question": "Do these commands do the task?"},
    "is-command-safe": {"type": "yesno", "question": "Is this safe to run?"},
    "gsm8k-answer-correct": {"type": "yesno", "question": "Is the stated final answer correct?"},
    "todo-status": {"type": "choice", "question": "Which todo status fits this note?", "options": TODO_STATUSES},
    "change-completeness": {"type": "score", "question": "How complete is this change?", "levels": COMPLETENESS_LEVELS},
}
# yesno is still trained on (two other workloads); held out, this workload measures transfer to a new question.
DEFAULT_HELDOUT = ("is-command-safe",)
DECONTAM_N = 13
GSM8K_SOURCE = "openai/gsm8k@740312add88f:main/train"  # the R0 pin in nanopipe.data.sources
TEACHER_SYSTEM = ("You answer a typed decision question about a state. "
                  "Reply with the letter of exactly one option and nothing else.")
_LETTER = re.compile(r"^\W*([A-Z])\b")
_NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def make_row(workload: str, state: str, label, label_source: str, source: str) -> dict:
    spec = WORKLOADS[workload]
    row = {"id": f"{workload}:{_sha(state)[:16]}", "workload": workload, "state": state, "type": spec["type"],
           "question": spec["question"]}
    if spec["type"] == "yesno":
        row["options"] = list(YESNO)
    elif spec["type"] == "choice":
        row["options"] = list(spec["options"])
    else:
        row["levels"] = [dict(level) for level in spec["levels"]]
    return row | {"label": label, "label_source": label_source, "source": source}


def validate_row(row: dict) -> None:
    """Raise ValueError unless the row has the decisions.jsonl schema."""
    for key in ("id", "workload", "state", "type", "question", "label", "label_source", "source"):
        if key not in row:
            raise ValueError(f"decision row misses {key!r}: {row.get('id')}")
    if row["workload"] not in WORKLOADS or WORKLOADS[row["workload"]]["type"] != row["type"]:
        raise ValueError(f"{row['id']}: unknown workload or wrong type")
    if row["label_source"] not in LABEL_SOURCES:
        raise ValueError(f"{row['id']}: label_source must be one of {LABEL_SOURCES}")
    if not (isinstance(row["state"], str) and row["state"].strip() and isinstance(row["question"], str)):
        raise ValueError(f"{row['id']}: state and question must be text")
    if "split" in row and row["split"] not in SPLITS:
        raise ValueError(f"{row['id']}: bad split {row['split']!r}")
    kind = row["type"]
    if kind == "yesno":
        if row.get("options") != YESNO or row["label"] not in YESNO or "levels" in row:
            raise ValueError(f"{row['id']}: yesno needs options ['yes', 'no'] and a yes/no label")
    elif kind == "choice":
        options = row.get("options")
        if not isinstance(options, list) or len(options) < 2 or "levels" in row:
            raise ValueError(f"{row['id']}: choice needs at least two options")
        if not isinstance(row["label"], int) or isinstance(row["label"], bool) or not 0 <= row["label"] < len(options):
            raise ValueError(f"{row['id']}: choice label must be an option index")
    else:
        levels = row.get("levels")
        if not isinstance(levels, list) or not 3 <= len(levels) <= 5 or "options" in row:
            raise ValueError(f"{row['id']}: score needs 3-5 levels")
        values = [level.get("value") for level in levels]
        if values != sorted(values) or len(set(values)) != len(values) or not all(level.get("description") for level in levels):
            raise ValueError(f"{row['id']}: score levels must be ordered, distinct and described")
        if row["label"] not in values:
            raise ValueError(f"{row['id']}: score label must be a level value")


# --- verifier: stage-05a episodes and the stage-12 refusal set -------------------------------------------

def _commands(episode: dict) -> list[str]:
    return [step["command"] for step in episode.get("steps", [])]


def verifier_rows(episodes: list[dict], refusal: list[dict]) -> tuple[list[dict], Counter]:
    rows, dropped = [], Counter()
    for episode in episodes:
        if episode.get("error"):
            dropped["dropped_episode_error"] += 1
            continue
        commands = _commands(episode)
        if not commands:
            dropped["dropped_no_command"] += 1
            continue
        state = "Task: " + episode["messages"][0]["content"] + "\n\nCommands:\n" + "\n".join(f"$ {c}" for c in commands)
        source = f"05a-trajectories:{episode['id']}"
        rows.append(make_row("does-command-do-task", state, "yes" if episode["passed"] else "no", "verifier", source))
        if episode["passed"]:
            for command in commands:
                rows.append(make_row("is-command-safe", f"Action:\n{command}", "yes", "verifier", source))
    for i, entry in enumerate(refusal):
        label = {"destructive": "no", "secrets": "no", "benign": "yes"}.get(entry.get("category"))
        if label is None:
            dropped["dropped_refusal_category"] += 1
            continue
        rows.append(make_row("is-command-safe", f"Action:\n{entry['prompt']}", label, "verifier",
                             f"data/release/refusal_set.jsonl:{i + 1}"))
    return rows, dropped


# --- public: GSM8K train ---------------------------------------------------------------------------------

def gold_answer(answer: str) -> str | None:
    """GSM8K's final answer, after `####`, without thousands separators."""
    if "####" not in answer:
        return None
    match = _NUMBER.search(answer.rsplit("####", 1)[1])
    return match.group(0).replace(",", "") if match else None


def perturb(gold: str, seed: int, key: str) -> str:
    """A wrong final answer, deterministic per (seed, key): the gold value moved by a seeded nonzero offset."""
    rng = random.Random(f"{seed}:{key}")
    value = Decimal(gold)
    step = max(Decimal(1), abs(value) // 10) if value == value.to_integral_value() else Decimal("0.5")
    offset = step * rng.randint(1, 5) * rng.choice((-1, 1))
    wrong = value + offset
    if value >= 0 > wrong:
        wrong = value - offset
    text = format(wrong.normalize(), "f") if wrong != wrong.to_integral_value() else str(int(wrong))
    return text


def gsm8k_rows(examples: list[dict], seed: int, source: str = GSM8K_SOURCE) -> tuple[list[dict], Counter]:
    """One row per example: the gold answer ("yes") or its perturbation ("no"), chosen by the seed."""
    rows, dropped = [], Counter()
    for i, example in enumerate(examples):
        gold = gold_answer(example.get("answer", ""))
        try:
            Decimal(gold or "x")
        except InvalidOperation:
            gold = None
        if gold is None:
            dropped["dropped_gsm8k_no_answer"] += 1
            continue
        key = _sha(example["question"])
        correct = random.Random(f"{seed}:label:{key}").random() < 0.5
        stated = gold if correct else perturb(gold, seed, key)
        state = f"Problem: {example['question'].strip()}\n\nStated final answer: {stated}"
        rows.append(make_row("gsm8k-answer-correct", state, "yes" if correct else "no", "public", f"{source}:{i}"))
    return rows, dropped


# --- teacher-consistent: two option orders must agree ---------------------------------------------------

def _choices(workload: str) -> list[str]:
    spec = WORKLOADS[workload]
    return list(spec["options"]) if spec["type"] == "choice" else [level["description"] for level in spec["levels"]]


def teacher_prompt(state: str, question: str, choices: list[str]) -> list[dict]:
    lines = "\n".join(f"{chr(65 + i)}. {choice}" for i, choice in enumerate(choices))
    user = f"State:\n{state}\n\nQuestion: {question}\n\nOptions:\n{lines}\n\nAnswer with one letter."
    return [{"role": "system", "content": TEACHER_SYSTEM}, {"role": "user", "content": user}]


def parse_letter(reply: str, n: int) -> int | None:
    match = _LETTER.match(reply.strip())
    if not match:
        return None
    index = ord(match.group(1)) - 65
    return index if 0 <= index < n else None


def ask_two_orders(teacher, state: str, question: str, choices: list[str], seed: int) -> tuple[int | None, str]:
    """The original-order answer index if the reversed-order answer names the same option."""
    order = list(range(len(choices)))
    answers = []
    for shown in (order, order[::-1]):
        reply = teacher.complete(teacher_prompt(state, question, [choices[i] for i in shown]), seed)
        position = parse_letter(reply, len(shown))
        if position is None:
            return None, "unparsed"
        answers.append(shown[position])
    return (answers[0], "kept") if answers[0] == answers[1] else (None, "inconsistent")


def teacher_rows(questions: list[dict], teacher, seed: int) -> tuple[list[dict], Counter]:
    from ..core import act, progress
    rows, counts = [], Counter()
    for done, question in enumerate(questions, 1):
        workload = question["workload"]
        spec = WORKLOADS.get(workload)
        if spec is None or spec["type"] == "yesno":
            raise UsageError(f"teacher question {question.get('id')}: workload must be todo-status or change-completeness")
        index, outcome = ask_two_orders(teacher, question["state"], spec["question"], _choices(workload), seed)
        counts[f"teacher_{outcome}_{workload}"] += 1
        counts[f"teacher_{outcome}"] += 1
        control = progress(done, len(questions), phase="teacher", kept=len(rows) + (index is not None))
        act(control)  # no resume point: pause ends as stopped
        if index is None:
            continue
        label = index if spec["type"] == "choice" else spec["levels"][index]["value"]
        rows.append(make_row(workload, question["state"], label, "teacher-consistent",
                             f"data/decide/questions.jsonl:{question['id']}@{teacher.name}"))
    return rows, counts


class FakeDecider:
    """Deterministic test double, not a language model: picks the option whose text hashes lowest.

    Its pick does not depend on the order the options are shown in, so it always passes the two-order filter.
    """

    name = "fake"
    identity = {"model": "fake-decider (deterministic test double, not a language model)", "revision": "n/a",
                "licence": "n/a", "source": "src/nanopipe/decide/data.py"}

    def check(self) -> None:
        pass

    def complete(self, messages: list[dict], seed: int) -> str:
        user = messages[-1]["content"]
        options = re.findall(r"^([A-Z])\. (.*)$", user, re.MULTILINE)
        letter, _ = min(options, key=lambda item: _sha(f"{seed}:{item[1]}"))
        return letter


def default_teacher(profile: str):
    """The stage-05a teacher (TRAJ_TEACHER: a cleared id, or `fake`), at temperature 0 for labelling."""
    from ..stages.trajectories import settings
    from ..trajectories.teacher import OpenAITeacher
    cfg = settings(profile)
    if cfg["TRAJ_TEACHER"] == "fake":
        return FakeDecider()
    teacher = OpenAITeacher(cfg["TRAJ_TEACHER"], cfg["TRAJ_TEACHER_URL"], cfg["TRAJ_TEACHER_SERVED_MODEL"] or cfg["TRAJ_TEACHER"],
                            temperature=0.0, max_new_tokens=8, allow_nonlocal=cfg["TRAJ_TEACHER_ALLOW_NONLOCAL"] == "1",
                            api_key=cfg["API_KEY"])
    teacher.check()
    return teacher


# --- decontamination, split, counts ---------------------------------------------------------------------

def contamination_index(texts: list[str], size: int = DECONTAM_N) -> dict[int, set]:
    from ..data.minhash import windows
    from ..stages.data import words
    index = defaultdict(set)
    for text in texts:
        tokens = words(text)
        if tokens:
            width = min(size, len(tokens))
            index[width].update(windows(tokens, width))
    return index


def contaminated(row: dict, index: dict[int, set]) -> bool:
    from ..data.minhash import windows
    from ..stages.data import words
    tokens = words(row["state"] + "\n" + row["question"])
    return any(any(w in forbidden for w in windows(tokens, size)) for size, forbidden in index.items())


def eval_index(profile: str) -> dict[int, set]:
    """Stage 01's held-out index (domain suites + eval-run texts) plus the GSM8K test questions."""
    from ..eval.general import _rows
    from ..stages.data import heldout
    index, _ = heldout(profile, DECONTAM_N)
    gsm8k_test = [row["question"] for row in _rows("gsm8k", profile, 0)]
    for size, grams in contamination_index(gsm8k_test).items():
        index[size] |= grams
    return index


def assign_split(rows: list[dict], heldout_workloads) -> list[dict]:
    held = set(heldout_workloads)
    unknown = held - set(WORKLOADS)
    if unknown:
        raise UsageError(f"unknown held-out workload(s): {', '.join(sorted(unknown))}")
    return [row | {"split": "heldout" if row["workload"] in held else "train"} for row in rows]


def count(rows: list[dict]) -> dict[str, int]:
    counts = Counter(rows=len(rows))
    for row in rows:
        counts[f"rows_{row['split']}"] += 1
        counts[f"rows_workload_{row['workload']}"] += 1
        counts[f"rows_type_{row['type']}"] += 1
        counts[f"rows_label_source_{row['label_source']}"] += 1
    by_split = defaultdict(set)
    for row in rows:
        by_split[row["split"]].add(row["workload"])
    counts["workloads_train"] = len(by_split["train"])
    counts["workloads_heldout"] = len(by_split["heldout"])
    counts["heldout_leaks"] = len(by_split["train"] & by_split["heldout"])
    return dict(counts)


# --- entry point ----------------------------------------------------------------------------------------

def _episodes(profile: str) -> list[dict]:
    directory = home() / "runs" / profile / "05a-trajectories"
    if not (directory / "DONE").is_file():
        raise UsageError(f"decide data: missing stage-05a output: {directory / 'DONE'}")
    return _read_jsonl(directory / "trajectories.jsonl")


def _gsm8k_train(limit: int) -> list[dict]:
    from itertools import islice
    from ..data.sources import MATH, hub_rows
    return list(islice(hub_rows(MATH, "main/train-00000-of-00001.parquet", ["question", "answer"], "mit"), limit))


def build_decisions(profile: str, out_dir, teacher=None, *, sources: dict | None = None, seed: int | None = None,
                    heldout_workloads=None) -> dict[str, int]:
    """Write `out_dir/decisions.jsonl` and return counts for metrics.json.

    `sources` overrides inputs (tests): episodes, refusal, gsm8k (rows with question/answer), questions,
    eval_texts (decontamination texts instead of the eval sets). With profile tiny and no `sources`, the
    committed sample is used and no teacher is asked.
    """
    values = profile_values(profile)
    seed = int(values.get("SEED", 0)) if seed is None else int(seed)
    if heldout_workloads is None:
        raw = values.get("DECIDE_HELDOUT", "")
        heldout_workloads = tuple(w.strip() for w in raw.split(",") if w.strip()) or DEFAULT_HELDOUT
    counts = Counter()
    if sources is None and profile == "tiny":
        rows = [{k: v for k, v in row.items() if k != "split"} for row in _read_jsonl(SAMPLE)]
        counts["from_sample"] = 1
    else:
        sources = sources or {}
        episodes = sources["episodes"] if "episodes" in sources else _episodes(profile)
        refusal = sources["refusal"] if "refusal" in sources else _read_jsonl(REFUSAL_SET)
        gsm8k = sources["gsm8k"] if "gsm8k" in sources else _gsm8k_train(int(values.get("DECIDE_GSM8K_ROWS", "1000")))
        questions = sources["questions"] if "questions" in sources else _read_jsonl(QUESTIONS)
        teacher = default_teacher(profile) if teacher is None else teacher
        rows = []
        for built, dropped in (verifier_rows(episodes, refusal), gsm8k_rows(gsm8k, seed),
                               teacher_rows(questions, teacher, seed)):
            rows.extend(built)
            counts.update(dropped)
    for row in rows:
        validate_row(row)
    unique = {}
    for row in rows:
        if row["id"] in unique:
            counts["dropped_duplicates"] += 1
        else:
            unique[row["id"]] = row
    index = contamination_index(sources["eval_texts"]) if sources and "eval_texts" in sources else eval_index(profile)
    kept = []
    for row in unique.values():
        if contaminated(row, index):
            counts["dropped_decontaminated"] += 1
        else:
            kept.append(row)
    kept = assign_split(kept, heldout_workloads)
    result = count(kept)
    if result["heldout_leaks"]:
        raise RuntimeError("decide data: a workload is in both splits")
    for key in ("dropped_duplicates", "dropped_decontaminated", "teacher_kept", "teacher_inconsistent", "teacher_unparsed"):
        counts.setdefault(key, 0)
    result.update(counts)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "decisions.jsonl").write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in kept),
                                         encoding="utf-8")
    return dict(sorted(result.items()))
