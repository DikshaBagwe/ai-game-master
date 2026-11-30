"""A minimal client for an OpenAI-compatible chat completions API."""

import re
import time

import httpx

from app.ai import ModelUnavailable


class LLMClient:
    def __init__(self, base_url: str, model: str, api_key: str, transport=None):
        self.model = model
        self._http = httpx.Client(
            base_url=base_url.rstrip("/") + "/",
            headers={"Authorization": f"Bearer {api_key}"},
            transport=transport,
            trust_env=False,  # never route the local model through a proxy
        )

    def chat(
        self, messages: list[dict], deadline: float, max_tokens: int,
        temperature: float, schema: dict | None = None,
    ) -> str:
        """Return the reply text, with any "thinking" section removed.

        `deadline` is a time.monotonic() value that bounds the whole call.
        """
        payload = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
        }
        # Optional features. Servers that reject them get a second, plain request.
        extras = {"reasoning_effort": "none"}  # turns Qwen3 thinking off in Ollama
        if schema:
            extras["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "reply", "schema": schema},
            }
        response = self._post({**payload, **extras}, deadline)
        if response.status_code in (400, 422):
            response = self._post(payload, deadline)
        if response.status_code != 200:
            raise ModelUnavailable(f"model server returned {response.status_code}")
        try:
            content = response.json()["choices"][0]["message"]["content"] or ""
        except (ValueError, KeyError, IndexError, TypeError) as error:
            raise ModelUnavailable("unreadable reply from the model server") from error
        return strip_thinking(content)

    def _post(self, payload: dict, deadline: float) -> httpx.Response:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ModelUnavailable("model call ran out of time")
        try:
            return self._http.post("chat/completions", json=payload, timeout=remaining)
        except httpx.HTTPError as error:
            raise ModelUnavailable(f"{type(error).__name__}: {error}") from error


def strip_thinking(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    # An unclosed block means the reply was cut off while still thinking.
    return text.split("<think>")[0].split("</think>")[-1].strip()
