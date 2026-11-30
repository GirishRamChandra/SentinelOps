"""Structured model transport. Each call performs at most one inference attempt."""

import http.client
import json
from collections import deque
from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel


@dataclass(frozen=True)
class ModelReply:
    content: str
    prompt_tokens: int | None = None
    output_tokens: int | None = None


class ModelError(Exception):
    """A sanitized provider failure."""


class ModelTimeout(ModelError):
    """The inference request timed out."""


class ModelProvider(Protocol):
    name: str

    def generate(
        self, system: str, data: str, schema: type[BaseModel], timeout: float
    ) -> ModelReply: ...


class OllamaProvider:
    """Local-only Ollama chat adapter with JSON schema output."""

    def __init__(
        self, model: str = "qwen2.5-coder:7b", port: int = 11434, *, seed: int | None = None
    ):
        self.name = model
        self.port = port
        self.seed = seed

    def _request(self, path: str, timeout: float, payload: dict | None = None) -> dict:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            connection.request(
                "POST" if payload is not None else "GET",
                path,
                body=json.dumps(payload) if payload is not None else None,
                headers={"Content-Type": "application/json"},
            )
            response = connection.getresponse()
            if response.status != 200:
                raise ModelError(f"Ollama HTTP {response.status}")
            body = response.read(1_048_577)
            if len(body) > 1_048_576:
                raise ModelError("Ollama response exceeded size limit")
            parsed = json.loads(body)
            if not isinstance(parsed, dict):
                raise ModelError("Invalid Ollama response envelope")
            return parsed
        except TimeoutError as exc:
            raise ModelTimeout("Ollama request timed out") from exc
        except (OSError, http.client.HTTPException, ValueError) as exc:
            raise ModelError("Ollama connection or response failure") from exc
        finally:
            connection.close()

    def available(self, timeout: float = 3) -> bool:
        result = self._request("/api/tags", timeout)
        return any(model.get("name") == self.name for model in result.get("models", []))

    def generate(self, system, data, schema, timeout):
        response = self._request(
            "/api/chat",
            timeout,
            {
                "model": self.name,
                "stream": False,
                "format": schema.model_json_schema(),
                "options": {
                    "temperature": 0,
                    "num_predict": 640,
                    "num_ctx": 8192,
                    **({"seed": self.seed} if self.seed is not None else {}),
                },
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": data},
                ],
            },
        )
        message = response.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise ModelError("Ollama response did not contain text")
        return ModelReply(
            content, token_count(response, "prompt_eval_count"), token_count(response, "eval_count")
        )


def token_count(response: dict, field: str) -> int | None:
    value = response.get(field)
    return value if type(value) is int and value >= 0 else None


class ScriptedProvider:
    """Replay predetermined responses while retaining call contexts for assertions."""

    name = "scripted"

    def __init__(self, responses):
        self.responses = deque(responses)
        self.calls = []

    def generate(self, system, data, schema, timeout):
        self.calls.append((system, json.loads(data), schema, timeout))
        if not self.responses:
            raise ModelError("Script exhausted")
        item = self.responses.popleft()
        if isinstance(item, ModelError):
            raise item
        return ModelReply(json.dumps(item) if isinstance(item, dict) else item)
