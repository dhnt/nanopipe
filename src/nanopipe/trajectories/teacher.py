"""Teacher clients: an OpenAI-compatible HTTP endpoint and a deterministic fake."""
from __future__ import annotations

import time
from urllib.parse import urlparse

# Teachers cleared by the licence inventory (THIRD_PARTY.md section 3).
CLEARED_TEACHERS = {
    "qwen3-coder-30b-a3b-instruct": {
        "model": "Qwen/Qwen3-Coder-30B-A3B-Instruct",
        "revision": "b2cff646eb4bb1d68355c01b18ae02e7cf42d120",
        "licence": "Apache-2.0",
        "source": "https://huggingface.co/Qwen/Qwen3-Coder-30B-A3B-Instruct",
    },
    "qwen2.5-coder-1.5b-instruct": {  # smoke profile only (THIRD_PARTY.md section 3)
        "model": "Qwen/Qwen2.5-Coder-1.5B-Instruct",
        "revision": "2e1fd397ee46",
        "licence": "Apache-2.0",
        "source": "https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct",
    },
    "gpt-oss-20b": {
        "model": "openai/gpt-oss-20b",
        "revision": "6cee5e81ee83",
        "licence": "Apache-2.0",
        "source": "https://huggingface.co/openai/gpt-oss-20b",
    },
}
FAKE_IDENTITY = {
    "model": "fake-teacher (deterministic test double, not a language model)",
    "revision": "n/a",
    "licence": "n/a",
    "source": "src/nanopipe/trajectories/teacher.py",
}
LOOPBACK = ("127.0.0.1", "localhost", "::1")


class TeacherError(RuntimeError):
    pass


class OpenAITeacher:
    """Chat completions against a locally served model (llama.cpp `llama-server` or ollama)."""

    def __init__(self, teacher_id: str, base_url: str, served_model: str, temperature: float = 0.8,
                 max_new_tokens: int = 512, timeout: float = 300.0, allow_nonlocal: bool = False, api_key: str = ""):
        if teacher_id not in CLEARED_TEACHERS:
            raise TeacherError(f"teacher {teacher_id!r} is not licence-cleared; cleared: {', '.join(sorted(CLEARED_TEACHERS))}")
        host = urlparse(base_url).hostname
        if host not in LOOPBACK and not allow_nonlocal:
            raise TeacherError("teacher endpoint must be served locally (loopback); set TRAJ_TEACHER_ALLOW_NONLOCAL=1 for a self-hosted server elsewhere")
        self.name = teacher_id
        self.identity = dict(CLEARED_TEACHERS[teacher_id], served_model=served_model, local=host in LOOPBACK)
        self.base_url = base_url.rstrip("/")
        self.served_model = served_model
        self.temperature = temperature
        self.max_new_tokens = max_new_tokens
        self.timeout = timeout
        self.headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}

    def check(self) -> None:
        """Fail early when the endpoint is down; record the model names it reports."""
        import requests
        try:
            response = requests.get(f"{self.base_url}/models", headers=self.headers, timeout=10)
            response.raise_for_status()
            self.identity["server_models"] = sorted(str(m.get("id")) for m in response.json().get("data", []))
        except (requests.RequestException, ValueError) as exc:
            raise TeacherError(f"teacher endpoint not reachable: {type(exc).__name__}") from exc

    def complete(self, messages: list[dict], seed: int) -> str:
        import requests
        body = {"model": self.served_model, "messages": messages, "temperature": self.temperature,
                "max_tokens": self.max_new_tokens, "seed": seed, "stream": False}
        last = None
        for attempt in range(3):
            try:
                response = requests.post(f"{self.base_url}/chat/completions", json=body, headers=self.headers, timeout=self.timeout)
                response.raise_for_status()
                return response.json()["choices"][0]["message"]["content"] or ""
            except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as exc:
                last = exc
                time.sleep(attempt)
        raise TeacherError(f"teacher request failed: {type(last).__name__}")


class FakeTeacher:
    """Replays each task's reference solution, or a flawed one when the episode seed is odd.

    It never produces free text, so it is the only teacher allowed with the unsafe local sandbox.
    """

    name = "fake"

    def __init__(self, tasks: list[dict]):
        self.identity = dict(FAKE_IDENTITY)
        self.by_prompt = {task["prompt"]: task for task in tasks}

    def check(self) -> None:
        pass

    def complete(self, messages: list[dict], seed: int) -> str:
        prompt = next(m["content"] for m in messages if m["role"] == "user")
        commands = list(self.by_prompt[prompt]["reference"])
        if seed % 2:
            # Two kinds of failure: stop one step early, or do something useless.
            commands = commands[:-1] if (seed // 2) % 2 and len(commands) > 1 else ["true"]
        turn = sum(1 for m in messages if m["role"] == "assistant")
        if turn < len(commands):
            return f"```bash\n{commands[turn]}\n```"
        return "DONE"
