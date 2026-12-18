"""
BedrockProvider — Native AWS Bedrock LLM provider.

Calls the AWS Bedrock Converse API directly via httpx, authenticating with a
per-call api_key, the AWS_BEARER_TOKEN_BEDROCK env var, or a bearer token from
aws_bedrock_token_generator.
"""

import importlib
import logging
import os
from typing import Any, Dict, List, Optional

import httpx
from langchain_core.language_models import BaseLanguageModel

from .llm_providers import LLMProvider
from .model_utils import is_reasoning_model


class BedrockProvider(LLMProvider):
    """Native AWS Bedrock provider using the Converse API."""

    def __init__(
        self,
        logger: logging.Logger,
        model_name: str = "openai.gpt-5.6-luna",
        region: Optional[str] = None,
        temperature: float = 0,
        max_tokens: int = 4096,
        timeout: float = 300,
        api_key: Optional[str] = None,
    ) -> None:
        """Initialize the BedrockProvider."""
        super().__init__(logger)
        self.model_name = model_name
        self.region = region or os.environ.get("AWS_BEDROCK_REGION", "us-east-1")
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.api_key = api_key
        self.url = (
            f"https://bedrock-runtime.{self.region}.amazonaws.com/model/{model_name}/converse"
        )
        self.logger.info(f"BedrockProvider: model={model_name}, region={self.region}")

    def _get_token(self) -> str:
        """Get a bearer token from api_key override, env var, or aws_bedrock_token_generator."""
        if self.api_key:
            return self.api_key

        static_token = os.environ.get("AWS_BEARER_TOKEN_BEDROCK", "")
        if static_token:
            return static_token

        token_generator = importlib.import_module("aws_bedrock_token_generator")
        return str(token_generator.provide_token())

    def get_model(self) -> BaseLanguageModel:
        """Not used — BedrockProvider does not use langchain models."""
        raise NotImplementedError(
            "BedrockProvider does not use langchain models. Use invoke() directly."
        )

    def invoke(self, prompt: str) -> str:
        """Send a prompt to the Bedrock Converse API and return the response text."""
        token = self._get_token()
        headers: Dict[str, str] = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        }
        inference_config: Dict[str, Any] = {}
        if not is_reasoning_model(self.model_name):
            inference_config["temperature"] = self.temperature
        inference_config["maxTokens"] = self.max_tokens
        payload: Dict[str, Any] = {
            "messages": [{"role": "user", "content": [{"text": prompt}]}],
            "inferenceConfig": inference_config,
        }

        if is_reasoning_model(self.model_name):
            payload["additionalModelRequestFields"] = {"reasoning_effort": "none"}

        self.logger.debug(
            f"Sending prompt to {self.url} (model={self.model_name}, "
            f"prompt_len={len(prompt)}, region={self.region})"
        )

        try:
            response = httpx.post(self.url, json=payload, headers=headers, timeout=self.timeout)
            response.raise_for_status()
            data = response.json()

            content_blocks = data.get("output", {}).get("message", {}).get("content", [])
            if not content_blocks:
                raise ValueError("No content found in Bedrock response")

            text_parts: List[str] = []
            for block in content_blocks:
                if "text" in block:
                    text_parts.append(str(block["text"]))

            if not text_parts:
                raise ValueError("No text content found in Bedrock response blocks")

            content = "".join(text_parts)
            self.logger.debug(f"LLM response received (len={len(content)})")
            return content

        except httpx.HTTPStatusError as e:
            self.logger.error(f"HTTP error {e.response.status_code}: {e.response.text[:200]}")
            raise
        except httpx.ReadTimeout:
            self.logger.error(f"Request timed out after {self.timeout}s")
            raise
        except Exception as e:
            self.logger.error(f"Bedrock LLM call failed: {e}")
            raise
