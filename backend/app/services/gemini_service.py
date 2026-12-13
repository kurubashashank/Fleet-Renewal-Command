"""Gemini fallback LLM provider adapter using the official google-genai SDK."""
from __future__ import annotations

from typing import Any, Optional

from google import genai
from google.genai import types

from ..core.exceptions import ProviderError
from ..core.logging_config import sanitize_text


def _extract_interaction_text(interaction: Any) -> str:
    """Extract text from a Google GenAI Interactions API response object."""
    outputs = getattr(interaction, "outputs", None) or []
    parts = []
    for item in outputs:
        text = getattr(item, "text", None)
        if isinstance(text, str) and text.strip():
            parts.append(text.strip())
    if parts:
        return "\n".join(parts)
    text_attr = getattr(interaction, "text", None)
    if isinstance(text_attr, str) and text_attr.strip():
        return text_attr.strip()
    return ""


class GeminiService:
    """Fallback adapter for Gemini via google-genai (Interactions API with safe fallback)."""

    def __init__(self, api_key: Optional[str], model: str, timeout: float = 15.0) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self._client: Optional[genai.Client] = None

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _get_client(self) -> genai.Client:
        if not self.api_key:
            raise ProviderError("gemini", "not_configured", "GEMINI_API_KEY is not configured.")
        if self._client is None:
            http_options = types.HttpOptions(timeout=int(self.timeout * 1000))
            self._client = genai.Client(api_key=self.api_key, http_options=http_options)
        return self._client

    def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        """Call Gemini using Interactions API when supported, else models.generate_content."""
        client = self._get_client()
        combined_prompt = f"{system_prompt}\n\n{user_prompt}"

        # Attempt official Interactions API first if available in the SDK and supported by the key/model.
        interactions_api = getattr(client, "interactions", None)
        if interactions_api is not None and hasattr(interactions_api, "create"):
            try:
                interaction = interactions_api.create(
                    model=self.model,
                    input=combined_prompt,
                    store=False,
                )
                text = _extract_interaction_text(interaction)
                if text:
                    return text
            except Exception as exc:  # noqa: BLE001
                msg = sanitize_text(str(exc)).lower()
                # Fall back to standard generate_content only when Interactions API is unsupported for the key/model.
                if not any(tok in msg for tok in ("unsupported", "not found", "404", "400", "invalid", "interactions")):
                    raise ProviderError("gemini", "api_error", f"Gemini Interactions error: {sanitize_text(str(exc))}") from exc

        try:
            response = client.models.generate_content(
                model=self.model,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    response_mime_type="application/json",
                    temperature=0.1,
                ),
            )
            text = (getattr(response, "text", None) or "").strip()
            if not text:
                raise ProviderError("gemini", "empty_response", "Gemini returned an empty response.")
            return text
        except ProviderError:
            raise
        except TimeoutError as exc:
            raise ProviderError("gemini", "timeout", f"Gemini request timed out: {sanitize_text(str(exc))}") from exc
        except Exception as exc:  # noqa: BLE001
            raise ProviderError("gemini", "api_error", f"Gemini API error: {sanitize_text(str(exc))}") from exc
