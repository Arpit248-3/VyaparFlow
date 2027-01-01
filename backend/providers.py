"""Provider-specific HTTP and response envelopes. No database access."""

from dataclasses import dataclass
from typing import Protocol

import httpx
from pydantic import SecretStr


class Provider(Protocol):
    def generate(self, prompt: str, source: str, schema: dict) -> str | None:
        """Return JSON text, or None for a refusal or safety stop."""


class Unavailable(Exception):
    """A model or quota problem which an authorized fallback may resolve."""


class Transient(Exception):
    """A temporary service problem eligible for one retry."""


class InvalidOutput(Exception):
    """The response cannot safely be interpreted."""


def post(url: str, headers: dict, payload: dict, timeout: int = 6, *, files: dict | None = None) -> dict:
    request_body = {"data": payload, "files": files} if files else {"json": payload}
    try:
        response = httpx.post(
            url, headers=headers, timeout=timeout, follow_redirects=False, **request_body
        )
    except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError):
        raise Transient from None
    except httpx.HTTPError:
        raise InvalidOutput from None
    if response.status_code in (404, 429):
        raise Unavailable(f"HTTP {response.status_code}")
    if response.status_code in (408, 500, 502, 503, 504):
        raise Transient(f"HTTP {response.status_code}")
    if response.status_code != 200:
        raise InvalidOutput(f"HTTP {response.status_code}")
    try:
        body = response.json()
    except ValueError:
        raise InvalidOutput from None
    if not isinstance(body, dict):
        raise InvalidOutput
    return body


@dataclass(frozen=True)
class Gemini:
    key: SecretStr
    model: str

    def generate(self, prompt: str, source: str, schema: dict) -> str | None:
        body = post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            {"x-goog-api-key": self.key.get_secret_value()},
            {
                "systemInstruction": {"parts": [{"text": prompt}]},
                "contents": [{"role": "user", "parts": [{"text": source}]}],
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "responseJsonSchema": schema,
                    "maxOutputTokens": 1024,
                    "thinkingConfig": {"thinkingLevel": "minimal"},
                },
            },
        )
        if body.get("promptFeedback", {}).get("blockReason"):
            return None
        candidate = body["candidates"][0]
        if candidate["finishReason"] != "STOP":
            return None
        parts = candidate["content"]["parts"]
        return "".join(part["text"] for part in parts if not part.get("thought"))


@dataclass(frozen=True)
class Groq:
    key: SecretStr
    model: str

    def generate(self, prompt: str, source: str, schema: dict) -> str | None:
        body = post(
            "https://api.groq.com/openai/v1/chat/completions",
            {"Authorization": "Bearer " + self.key.get_secret_value()},
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": source},
                ],
                "reasoning_effort": "low",
                "max_completion_tokens": 1024,
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "bakery_order",
                        "strict": True,
                        "schema": schema,
                    },
                },
            },
        )
        choice = body["choices"][0]
        if choice["finish_reason"] != "stop" or choice["message"].get("refusal"):
            return None
        return choice["message"]["content"]
