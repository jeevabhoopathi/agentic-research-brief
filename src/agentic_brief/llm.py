"""OpenAI-compatible chat client.

The run path has no offline answer. If the key is missing, the process stops
and explains how to set one.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path


class LLMError(RuntimeError):
    pass


def load_dotenv(path: Path) -> None:
    """Load KEY=VALUE lines. Existing environment variables win."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass
class LLMConfig:
    api_key: str
    base_url: str
    model: str
    timeout_s: float = 600.0    

    @classmethod
    def from_env(cls) -> "LLMConfig":
        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise LLMError(
                "OPENAI_API_KEY is not set. This agent calls a live model and "
                "has no canned-answer mode. Copy .env.example to .env and set "
                "OPENAI_API_KEY, OPENAI_BASE_URL, and OPENAI_MODEL."
            )
        base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
        model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini").strip()
        if not model:
            raise LLMError("OPENAI_MODEL is empty.")
        return cls(api_key=api_key, base_url=base_url, model=model)


class LLM:
    def __init__(self, config: LLMConfig) -> None:
        self.config = config
        self.model_name = config.model

    def complete(self, messages: list[dict[str, str]]) -> str:
        url = f"{self.config.base_url}/chat/completions"
        body = json.dumps(
            {
                "model": self.config.model,
                "temperature": 0.2,
                "messages": messages,
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=body,
            headers={
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json",
                "User-Agent": "agentic-research-brief/1.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.config.timeout_s) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:800]
            raise LLMError(f"Model HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise LLMError(f"Model request failed: {exc.reason}") from exc
        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("Model response did not include a message.") from exc
        if not isinstance(content, str) or not content.strip():
            raise LLMError("Model returned an empty message.")
        return content
