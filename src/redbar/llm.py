"""The one small interface every agent uses to talk to a language model.

GroqLLM calls the real API. FakeLLM replays scripted answers, so tests
and demos run without an API key or network.
"""

import os
from collections.abc import Callable
from typing import Protocol

from groq import Groq
from pydantic import BaseModel

DEFAULT_MODEL = "openai/gpt-oss-120b"


class LLMReply(BaseModel):
    text: str
    input_tokens: int = 0
    output_tokens: int = 0


class LLM(Protocol):
    def complete(self, agent: str, system: str, user: str) -> LLMReply:
        """Return the model's answer. `agent` names the caller (for fakes and tracking)."""
        ...


class MissingAPIKey(RuntimeError):
    pass


class GroqLLM:
    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        key = api_key or os.environ.get("GROQ_API_KEY")
        if not key:
            raise MissingAPIKey("set GROQ_API_KEY in .env (see .env.example)")
        self.model = model or os.environ.get("REDBAR_MODEL", DEFAULT_MODEL)
        self._client = Groq(api_key=key)

    def complete(self, agent: str, system: str, user: str) -> LLMReply:
        response = self._client.chat.completions.create(
            model=self.model,
            temperature=0,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        )
        usage = response.usage
        return LLMReply(
            text=response.choices[0].message.content or "",
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0,
        )


# A scripted answer is either fixed text or a function of the prompt it receives.
Script = str | Callable[[str], str]


class FakeLLM:
    """Answers each agent from its own queue of scripted replies and records every call."""

    def __init__(self, scripts: dict[str, list[Script]]) -> None:
        self._scripts = {agent: list(replies) for agent, replies in scripts.items()}
        self.calls: list[tuple[str, str, str]] = []

    def complete(self, agent: str, system: str, user: str) -> LLMReply:
        self.calls.append((agent, system, user))
        queue = self._scripts.get(agent)
        if not queue:
            raise AssertionError(f"FakeLLM has no scripted reply left for {agent!r}")
        script = queue.pop(0)
        return LLMReply(text=script(user) if callable(script) else script)
