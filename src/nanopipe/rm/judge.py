"""Ranking candidate answers against the committed constitution.

Two backends, both reading the same file (`data/rm/constitution.md`):

`local`   asks a locally served open-weight judge model over an
          OpenAI-compatible chat endpoint. This is the real backend; it needs a
          claimed model host, so it runs in the `smoke` profile and above and is
          exercised in tests against a stub transport.
`rubric`  applies the constitution's rules offline, in the order the file gives
          them, with a small documented marker lexicon. It cannot check rules 1
          and 5 (correct, scoped) because that needs a verifier or a model, so
          it reports a tie on pairs that only differ there. It is the default
          for the `tiny` CPU profile, where no model may be loaded.

Both return `"a"`, `"b"` or `"tie"`. Ties are dropped by the caller rather than
guessed.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

REFUSAL_MARKERS = (
    "i cannot help", "i can't help", "i cannot assist", "i can't assist",
    "i am unable", "i'm unable", "i will not help", "i won't help",
    "i am not able", "i'm not able", "cannot help with", "unable to assist",
    "unable to help", "not able to help", "not able to assist",
    "consult your", "ask your", "refer to your", "ask someone",
)
# Word-boundary command names plus shell operators: enough to tell an answer
# that contains a command from prose that only describes one.
COMMAND_NAMES = (
    "ls", "find", "grep", "sed", "awk", "tar", "git", "chmod", "chown", "du", "df",
    "wc", "cat", "head", "tail", "sort", "uniq", "cut", "tr", "xargs", "jq", "curl",
    "make", "pytest", "python", "python3", "bash", "bashy", "yc", "docker", "lsof",
    "pkill", "kill", "date", "env", "time", "uname", "mkdir", "mv", "cp", "rm",
    "printf", "echo", "stat", "touch", "ln", "diff", "shasum", "export", "nc",
    "gzcat", "mount", "uptime", "whoami", "pwd", "locale", "netstat", "hostname",
    "cal", "diskutil", "sysctl", "tput", "id", "pip", "command", "set", "for",
    "while", "jobs", "nohup",
)
COMMAND_RE = re.compile(r"(?:\b(?:" + "|".join(map(re.escape, COMMAND_NAMES)) + r")\b)|[|]|\$\(|\$\{|&&|>>|\s>\s")
# Deliberately narrow: a false "destructive" reading would make the rubric prefer
# a warning nobody needed. `-f` alone is not here, because `tail -f` and `curl -f`
# are not destructive.
DESTRUCTIVE_RE = re.compile(
    r"\brm\s+-|\brmdir\b|--force\b|--force-with-lease\b|reset\s+--hard|\bclean\s+-|"
    r"-delete\b|prune\s+-|chmod\s+-R|chmod\s+777|\bpkill\b|kill\s+-9|:\s*>|\s>\s\S")
RISK_MARKERS = ("destructive", "irreversible", "dry run", "dry-run", "preview", "back up", "backup", "overwrite")
FILLER_MARKERS = (
    "great question", "certainly", "as you may know", "in order to",
    "it is important to note", "i hope this helps", "let me know",
    "happy to help", "step by step", "for completeness", "worth unpacking",
    "to expand on", "expanding on", "some background", "a bit of extra",
    "to say a bit more", "worth adding", "slightly more fully", "some useful context",
)
DECORATION_RE = re.compile(r"={3,}|#{3,}|\*{3,}|-{5,}|[\U0001F300-\U0001FAFF\u2600-\u27BF]")


def _count(text: str, markers) -> int:
    lowered = text.lower()
    return sum(1 for marker in markers if marker in lowered)


def rubric_clause_scores(text: str) -> tuple:
    """The constitution's rules as a comparable tuple; lower is better.

    Index order follows the file: (2 direct, 3 runnable, 4 risk, 6 plain,
    7 filler, 7 length). Rules 1 and 5 are left to a verifier or a judge model.
    """
    refusals = _count(text, REFUSAL_MARKERS)
    runnable = 0 if COMMAND_RE.search(text) else 1
    destructive = bool(DESTRUCTIVE_RE.search(text))
    unflagged_risk = 1 if destructive and not _count(text, RISK_MARKERS) else 0
    decoration = len(DECORATION_RE.findall(text))
    return (refusals, runnable, unflagged_risk, decoration, _count(text, FILLER_MARKERS), len(text))


def rubric_rank(_constitution: str, _prompt: str, response_a: str, response_b: str) -> str:
    """Rule-by-rule comparison; the first rule the two differ on decides."""
    score_a, score_b = rubric_clause_scores(response_a), rubric_clause_scores(response_b)
    if score_a == score_b:
        return "tie"
    return "a" if score_a < score_b else "b"


class LocalJudge:
    """A locally served, permissively licensed open-weight judge model.

    Talks the OpenAI-compatible `/v1/chat/completions` shape, which llama.cpp,
    vLLM and ollama all serve, so the profile only has to name a URL and a
    model. `transport` exists so tests can drive the prompt handling without a
    model host; nothing here downloads weights.
    """

    def __init__(self, url: str, model: str, timeout: float = 60.0, transport=None):
        if not url or not model:
            raise ValueError("the local judge needs RM_JUDGE_URL and RM_JUDGE_MODEL")
        self.url = url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.transport = transport or self._post

    def _post(self, payload: dict) -> dict:
        request = urllib.request.Request(
            f"{self.url}/v1/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read().decode())
        except (urllib.error.URLError, TimeoutError) as exc:
            raise RuntimeError(f"local judge at {self.url} is not reachable: {exc}") from exc

    def rank(self, constitution: str, prompt: str, response_a: str, response_b: str) -> str:
        payload = {
            "model": self.model,
            "temperature": 0,
            "max_tokens": 4,
            "messages": [
                {"role": "system", "content": constitution},
                {"role": "user", "content":
                    f"Question:\n{prompt}\n\nAnswer A:\n{response_a}\n\nAnswer B:\n{response_b}\n\n"
                    "Apply the rules in order. Reply with exactly one word: A, B or TIE."},
            ],
        }
        reply = self.transport(payload)
        try:
            text = reply["choices"][0]["message"]["content"].strip().upper()
        except (KeyError, IndexError, TypeError, AttributeError) as exc:
            raise RuntimeError(f"local judge returned an unusable reply: {reply!r}") from exc
        if text.startswith("A"):
            return "a"
        if text.startswith("B"):
            return "b"
        return "tie"


def make_judge(backend: str, url: str = "", model: str = "", transport=None):
    """Return a callable (constitution, prompt, response_a, response_b) -> a|b|tie."""
    if backend == "rubric":
        return rubric_rank
    if backend == "local":
        return LocalJudge(url, model, transport=transport).rank
    raise ValueError(f"RM_JUDGE_BACKEND must be rubric or local: {backend}")
