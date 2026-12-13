"""Grok (xAI) primary LLM provider adapter using OpenAI Responses API."""
from __future__ import annotations

from typing import Any, Optional

from openai import APIConnectionError, APIError, APITimeoutError, OpenAI, RateLimitError

from ..core.exceptions import ProviderError
from ..core.logging_config import sanitize_text


def _extract_responses_text(resp: Any) -> str:
    """Extract text content cleanly from an OpenAI-compatible Responses API payload."""
    text = getattr(resp, "output_text", None)
    if isinstance(text, str) and text.strip():
        return text.strip()
    output = getattr(resp, "output", None) or []
    parts = []
    for item in output:
        content = getattr(item, "content", None) or []
        for block in content:
            b_text = getattr(block, "text", None)
            if isinstance(b_text, str):
                parts.append(b_text)
    return "\n".join(parts).strip()


class GrokService:
    """Adapter for xAI Grok (https://api.x.ai/v1) and Groq Cloud (gsk_ keys via https://api.groq.com/openai/v1)."""

    def __init__(self, api_key: Optional[str], model: str, timeout: float = 15.0) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self._client: Optional[OpenAI] = None

    def _is_groq_key(self) -> bool:
        return bool(self.api_key and self.api_key.startswith("gsk_"))

    def _effective_base_url(self) -> str:
        return "https://api.groq.com/openai/v1" if self._is_groq_key() else "https://api.x.ai/v1"

    def effective_model(self) -> str:
        if self._is_groq_key() and self.model.startswith("grok-"):
            return "openai/gpt-oss-120b"
        return self.model

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _get_client(self) -> OpenAI:
        if not self.api_key:
            raise ProviderError("grok", "not_configured", "XAI_API_KEY is not configured.")
        if self._client is None:
            self._client = OpenAI(
                api_key=self.api_key,
                base_url=self._effective_base_url(),
                timeout=self.timeout,
                max_retries=0,
            )
        return self._client

    def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        """Send a structured JSON request to Groq Chat Completions (gsk_) or xAI Responses API."""
        client = self._get_client()
        model = self.effective_model()
        try:
            if self._is_groq_key():
                chat_resp = client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    response_format={"type": "json_object"},
                    temperature=0.1,
                )
                text = ((chat_resp.choices[0].message.content if chat_resp.choices else "") or "").strip()
            else:
                response = client.responses.create(
                    model=model,
                    instructions=system_prompt,
                    input=user_prompt,
                    store=False,
                )
                text = _extract_responses_text(response)
            if not text:
                raise ProviderError("grok", "empty_response", "Grok returned an empty response.")
            return text
        except ProviderError:
            raise
        except APITimeoutError as exc:
            raise ProviderError("grok", "timeout", f"Grok request timed out: {sanitize_text(str(exc))}") from exc
        except RateLimitError as exc:
            raise ProviderError("grok", "rate_limit", f"Grok rate limited: {sanitize_text(str(exc))}") from exc
        except (APIError, APIConnectionError) as exc:
            raise ProviderError("grok", "api_error", f"Grok API error: {sanitize_text(str(exc))}") from exc
        except Exception as exc:  # noqa: BLE001
            raise ProviderError("grok", "unexpected_error", f"Grok failure: {sanitize_text(str(exc))}") from exc
