"""
SimpleLLMProvider — Primary LLM provider using httpx directly.

Calls any OpenAI-compatible Chat Completions endpoint via httpx, bypassing the
openai SDK which has compatibility issues with local gateways (Flow, Ollama, etc.).
"""

import logging
import os
from typing import Dict, Optional

import httpx
from langchain_core.language_models import BaseLanguageModel

from .llm_providers import LLMProvider
from .model_utils import build_chat_params

PLACEHOLDER_KEYS = {"", "test-key", "dummy", "none", "placeholder", "fake"}


class SimpleLLMProvider(LLMProvider):
    """Primary LLM provider for OpenAI-compatible endpoints using httpx."""

    def __init__(
        self,
        logger: logging.Logger,
        model: str = "gpt-6-luna",
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        temperature: float = 0,
        max_tokens: int = 4096,
        timeout: float = 300,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> None:
        """Initialize the SimpleLLMProvider."""
        super().__init__(logger)
        self.model = model
        self.model_name = model
        self.api_key = api_key if api_key is not None else os.environ.get("OPENAI_API_KEY", "")
        self.base_url = (
            base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1"
        ).rstrip("/")
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.extra_headers = extra_headers or {}
        self.logger.info(f"SimpleLLMProvider: model={model}, base_url={self.base_url}")

    def get_model(self) -> BaseLanguageModel:
        """Not used — SimpleLLMProvider does not use langchain models."""
        raise NotImplementedError(
            "SimpleLLMProvider does not use langchain models. Use invoke() directly."
        )

    def _should_send_auth(self) -> bool:
        """Check if the API key is real (not a placeholder)."""
        return bool(self.api_key) and self.api_key.lower() not in PLACEHOLDER_KEYS

    def invoke(self, prompt: str) -> str:
        """Send a prompt to the LLM and return the response text."""
        url = f"{self.base_url}/chat/completions"
        payload = build_chat_params(
            model=self.model,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            messages=[{"role": "user", "content": prompt}],
            stream=False,
        )
        headers: Dict[str, str] = {"Content-Type": "application/json"}
        if self._should_send_auth():
            headers["Authorization"] = f"Bearer {self.api_key}"
        headers.update(self.extra_headers)

        self.logger.debug(
            f"Sending prompt to {url} (model={self.model}, prompt_len={len(prompt)}, "
            f"auth={'yes' if 'Authorization' in headers else 'no'})"
        )

        try:
            response = httpx.post(url, json=payload, headers=headers, timeout=self.timeout)

            if response.status_code == 400 and "reasoning_effort" in payload:
                self.logger.warning(
                    "HTTP 400 with reasoning_effort='none' — model may not support it. "
                    "Retrying without reasoning_effort and temperature (model defaults will apply)."
                )
                payload.pop("reasoning_effort")
                payload.pop("temperature", None)
                if "max_completion_tokens" in payload:
                    payload["max_tokens"] = payload.pop("max_completion_tokens")
                response = httpx.post(url, json=payload, headers=headers, timeout=self.timeout)

            response.raise_for_status()
            data = response.json()
            content = str(data["choices"][0]["message"]["content"])
            self.logger.debug(f"LLM response received (len={len(content)})")
            return content
        except httpx.HTTPStatusError as e:
            self.logger.error(f"HTTP error {e.response.status_code}: {e.response.text[:200]}")
            raise
        except httpx.ReadTimeout:
            self.logger.error(f"Request timed out after {self.timeout}s")
            raise
        except Exception as e:
            self.logger.error(f"LLM call failed: {e}")
            raise
