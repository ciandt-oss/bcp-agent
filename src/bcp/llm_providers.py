"""
LLM Providers for BCP Calculator

This module provides a unified interface for different LLM providers.

Recommended model: gpt-6-luna with temperature=0. This combination was
tested with the 13-dimensions pipeline and produces the lowest Coefficient of
Variation (CV) across repeated executions. All provider defaults use this model
and temperature unless overridden via environment variables or per-call arguments.
"""

import json
import logging
import os
from abc import ABC, abstractmethod
from typing import Any, Dict, Iterator, List, Optional
from urllib.parse import quote

import requests
from langchain_anthropic import ChatAnthropic
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel, BaseLanguageModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from langchain_openai import ChatOpenAI
from pydantic import model_validator

from .model_utils import is_reasoning_model

AGENT_ID_BCP_OSS = "046c72fe-99ed-4373-a71e-4a5587345a71"
FLOW_LITELLM_REQUEST_TIMEOUT_SECONDS = 300


def build_spend_logs_metadata(
    agent_name: str,
    agent_id: str,
    engine: str,
    additional_info: Dict[str, Any],
) -> str:
    """Build the x-litellm-spend-logs-metadata header value (one line, values percent-encoded)."""
    metadata = {
        "agent_name": quote(agent_name, safe=""),
        "agent_id": quote(agent_id, safe=""),
        "engine": quote(engine, safe=""),
        "additional_info": {k: quote(str(v), safe="") for k, v in additional_info.items()},
    }
    return json.dumps(metadata)


class LLMProvider(ABC):
    """Base abstract class for LLM providers."""

    def __init__(self, logger: logging.Logger) -> None:
        """Initialize the LLM provider."""
        self.logger = logger
        self.model_name: str = ""
        self.temperature: float = 0.0

    @abstractmethod
    def get_model(self) -> BaseLanguageModel:
        """Get the LLM model for this provider."""
        pass

    def invoke(self, prompt: str) -> str:
        """Invoke the LLM with a prompt."""
        self.logger.debug("Sending prompt to LLM")
        chain = self.get_model() | StrOutputParser()
        response = chain.invoke(prompt)
        self.logger.debug("Received response from LLM")
        return str(response)


class OpenAIProvider(LLMProvider):
    """OpenAI provider implementation."""

    def __init__(
        self,
        logger: logging.Logger,
        model_name: str = "gpt-6-luna",
        temperature: float = 0,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
    ) -> None:
        """Initialize the OpenAI provider."""
        super().__init__(logger)
        self.model_name = model_name
        self.temperature = temperature
        self.api_key = api_key
        self.base_url = base_url if base_url is not None else os.environ.get("OPENAI_BASE_URL")
        self.logger.info(f"Initialized OpenAI provider with model {model_name}")

    def get_model(self) -> BaseLanguageModel:
        """Get the OpenAI model."""
        kwargs: Dict[str, Any] = {"model": self.model_name, "temperature": self.temperature}
        if self.base_url:
            kwargs["base_url"] = self.base_url
        if self.api_key:
            kwargs["api_key"] = self.api_key
        return ChatOpenAI(**kwargs)


class ClaudeProvider(LLMProvider):
    """Anthropic Claude provider implementation."""

    def __init__(
        self,
        logger: logging.Logger,
        model_name: str = "claude-sonnet-4-6",
        temperature: float = 0,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
    ) -> None:
        """Initialize the Claude provider."""
        super().__init__(logger)
        self.model_name = model_name
        self.temperature = temperature
        self.api_key = api_key
        self.base_url = base_url if base_url is not None else os.environ.get("ANTHROPIC_BASE_URL")
        self.logger.info(f"Initialized Claude provider with model {model_name}")

    def get_model(self) -> BaseLanguageModel:
        """Get the Claude model configured for deterministic BCP scoring."""
        kwargs: Dict[str, Any] = {"model": self.model_name, "temperature": self.temperature}

        thinking = os.environ.get("ANTHROPIC_THINKING", '{"type": "disabled"}')
        reasoning_effort = os.environ.get("ANTHROPIC_REASONING_EFFORT", "low")

        try:
            kwargs["thinking"] = json.loads(thinking)
        except (ValueError, TypeError):
            pass

        kwargs["reasoning_effort"] = reasoning_effort

        if self.api_key:
            kwargs["api_key"] = self.api_key
        if self.base_url:
            kwargs["anthropic_api_url"] = self.base_url
        return ChatAnthropic(**kwargs)


class FlowLiteLLMChatModel(BaseChatModel):
    """Custom implementation for Flow's LiteLLM Proxy Chat Completions API.

    Key characteristics:
    - URL: {base_url}/v1/chat/completions (calls /v1/chat/completions directly)
    - Auth header: Authorization: Bearer (JWT from FLOW_LITELLM_TOKEN_JWT)
    - Ident headers: User-Agent {engine}/{agent_name} and
      x-litellm-spend-logs-metadata with agent_name/agent_id/engine/additional_info
    - Payload: temperature/max_tokens omitted for gpt-5/nano reasoning models
    """

    base_url: str
    flow_tenant: Optional[str]
    flow_agent: Optional[str]
    model_name: str
    temperature: float
    max_tokens: int
    api_key: Optional[str]
    agent_engine: str = "bcp-oss"
    agent_name: str = "bcp-calculator-13dimensions"
    agent_id: str = AGENT_ID_BCP_OSS

    class Config:
        arbitrary_types_allowed = True
        extra = "forbid"

    @model_validator(mode="before")
    @classmethod
    def validate_environment(cls, values: Dict[str, Any]) -> Dict[str, Any]:
        """Validate that the environment is properly set up for LiteLLM."""
        values["model_name"] = values.get("model_name") or "gpt-6-luna"
        values["temperature"] = values.get("temperature") or 0.0
        values["max_tokens"] = values.get("max_tokens") or 4096
        values["base_url"] = values.get("base_url") or "https://flow.ciandt.com/flow-litellm"
        return values

    def _llm_type(self) -> str:  # type: ignore[override]
        """Return type of LLM."""
        return "flow-litellm"

    def _convert_messages_to_flow_format(self, messages: List[BaseMessage]) -> List[Dict[str, Any]]:
        """Convert LangChain messages to Flow API format."""
        flow_messages: List[Dict[str, Any]] = []
        for message in messages:
            if message.type == "human":
                flow_messages.append({"role": "user", "content": message.content})
            elif message.type == "ai":
                flow_messages.append({"role": "assistant", "content": message.content})
            elif message.type == "system":
                flow_messages.append({"role": "system", "content": message.content})
            else:
                flow_messages.append({"role": "user", "content": str(message.content)})
        return flow_messages

    def _generate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        """Generate completion from FlowLiteLLM Proxy API."""
        flow_messages = self._convert_messages_to_flow_format(messages)

        headers: Dict[str, str] = {
            "Content-Type": "application/json",
            "accept": "application/json",
        }

        flow_tenant = self.flow_tenant
        flow_agent = self.flow_agent
        api_key = self.api_key
        base_url = self.base_url
        max_tokens = self.max_tokens
        temperature = self.temperature
        model_name = self.model_name

        if flow_tenant:
            headers["FlowTenant"] = flow_tenant
        if flow_agent:
            headers["FlowAgent"] = flow_agent
        headers["FlowChannel"] = "bcp"
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        headers["User-Agent"] = f"{self.agent_engine}/{self.agent_name}"
        headers["x-litellm-spend-logs-metadata"] = build_spend_logs_metadata(
            agent_name=self.agent_name,
            agent_id=self.agent_id,
            engine=self.agent_engine,
            additional_info={"provider": "flow-openai", "model": model_name},
        )

        url = f"{base_url}/v1/chat/completions"

        payload: Dict[str, Any]
        if is_reasoning_model(model_name):
            payload = {
                "model": model_name,
                "messages": flow_messages,
                "reasoning_effort": "none",
                "temperature": temperature,
                "max_completion_tokens": max_tokens,
            }
        else:
            payload = {
                "model": model_name,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "messages": flow_messages,
            }

        if stop:
            payload["stop"] = stop

        try:
            response = requests.post(
                url,
                json=payload,
                headers=headers,
                timeout=FLOW_LITELLM_REQUEST_TIMEOUT_SECONDS,
            )

            if response.status_code == 400 and "reasoning_effort" in payload:
                payload.pop("reasoning_effort")
                payload.pop("temperature", None)
                if "max_completion_tokens" in payload:
                    payload["max_tokens"] = payload.pop("max_completion_tokens")
                response = requests.post(
                    url,
                    json=payload,
                    headers=headers,
                    timeout=FLOW_LITELLM_REQUEST_TIMEOUT_SECONDS,
                )

            response.raise_for_status()
            data = response.json()

            if "choices" in data and len(data["choices"]) > 0:
                message_content = data["choices"][0]["message"]["content"]
                chat_generation = ChatGeneration(message=AIMessage(content=message_content))
                return ChatResult(generations=[chat_generation])
            raise ValueError("No message content found in response")
        except Exception as e:
            raise RuntimeError(f"Error calling FlowLiteLLM API: {str(e)}")

    def _stream(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> Iterator[ChatGenerationChunk]:
        """Stream completion from FlowLiteLLM API (not implemented)."""
        raise NotImplementedError("Streaming not implemented for FlowLiteLLMChatModel")


class FlowLiteLLMProvider(LLMProvider):
    """Flow LiteLLM proxy provider implementation."""

    def __init__(
        self,
        logger: logging.Logger,
        model_name: str = "gpt-6-luna",
        temperature: float = 0,
        max_tokens: int = 4096,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        flow_tenant: Optional[str] = None,
        flow_agent: Optional[str] = None,
    ) -> None:
        """Initialize the Flow LiteLLM provider."""
        super().__init__(logger)
        self.model_name = model_name
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.base_url = (
            base_url
            if base_url is not None
            else os.environ.get("FLOW_LLM_LITE_HOST") or "https://flow.ciandt.com/flow-litellm"
        )
        self.flow_tenant = (
            flow_tenant if flow_tenant is not None else os.environ.get("FLOW_TENANT", "flowteam")
        )
        self.flow_agent = (
            flow_agent if flow_agent is not None else os.environ.get("FLOW_AGENT", "bcp-opensource")
        )
        self.api_key = (
            api_key if api_key is not None else os.environ.get("FLOW_LITELLM_TOKEN_JWT", "")
        )
        self.logger.info(f"Initialized Flow LiteLLM provider with model {model_name}")

        if not self.api_key:
            raise RuntimeError(
                "FLOW_LITELLM_TOKEN_JWT env var not set. "
                "Provide the JWT token for the Flow LiteLLM proxy."
            )

    def get_model(self) -> BaseLanguageModel:
        """Get the Flow LiteLLM model."""
        return FlowLiteLLMChatModel(
            base_url=self.base_url,
            model_name=self.model_name,
            flow_tenant=self.flow_tenant,
            flow_agent=self.flow_agent,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            api_key=self.api_key,
        )


def get_provider(
    provider_name: str,
    logger: logging.Logger,
    model_name: Optional[str] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    flow_tenant: Optional[str] = None,
    flow_agent: Optional[str] = None,
    region: Optional[str] = None,
) -> LLMProvider:
    """Get the LLM provider based on the provider name and optional per-call overrides.

    Args:
        provider_name: Provider key ('openai', 'claude', 'flow-openai', 'bedrock',
                       'openrouter', 'huggingface')
        logger: The logger instance
        model_name: Optional per-call model identifier override
        api_key: Optional per-call API key or token override
        base_url: Optional per-call endpoint base URL override
        flow_tenant: Optional per-call Flow tenant override
        flow_agent: Optional per-call Flow agent override
        region: Optional per-call AWS Bedrock region override

    Returns:
        Configured LLMProvider instance

    Raises:
        ValueError: If the provider name is not supported
    """
    provider_key = provider_name.lower()
    resolved_model = model_name.strip() if model_name and model_name.strip() else None

    if provider_key == "openai":
        from .simple_llm_provider import SimpleLLMProvider

        effective_model = resolved_model or os.environ.get("OPENAI_MODEL_NAME", "gpt-6-luna")
        return SimpleLLMProvider(
            logger,
            model=effective_model,
            api_key=api_key,
            base_url=base_url,
        )

    if provider_key == "claude":
        effective_model = resolved_model or os.environ.get(
            "ANTHROPIC_MODEL_NAME", "claude-sonnet-4-6"
        )
        return ClaudeProvider(
            logger,
            model_name=effective_model,
            api_key=api_key,
            base_url=base_url,
        )

    if provider_key == "flow-openai":
        effective_model = (
            resolved_model
            or os.environ.get("FLOW_LITELLM_MODEL_NAME")
            or os.environ.get("FLOW_MODEL_NAME", "gpt-6-luna")
        )
        max_tokens = int(
            os.environ.get("FLOW_LITELLM_MAX_TOKENS") or os.environ.get("FLOW_MAX_TOKENS", "4096")
        )
        temperature = float(os.environ.get("FLOW_LITELLM_TEMPERATURE", "0"))
        flow_kwargs: Dict[str, Any] = {
            "model_name": effective_model,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if api_key is not None:
            flow_kwargs["api_key"] = api_key
        if base_url is not None:
            flow_kwargs["base_url"] = base_url
        if flow_tenant is not None:
            flow_kwargs["flow_tenant"] = flow_tenant
        if flow_agent is not None:
            flow_kwargs["flow_agent"] = flow_agent
        return FlowLiteLLMProvider(logger, **flow_kwargs)

    if provider_key == "bedrock":
        from .bedrock_provider import BedrockProvider

        effective_model = resolved_model or os.environ.get(
            "FLOW_BEDROCK_MODEL_NAME", "openai.gpt-5.6-luna"
        )
        max_tokens = int(os.environ.get("FLOW_BEDROCK_MAX_TOKENS", "4096"))
        temperature = float(os.environ.get("FLOW_BEDROCK_TEMPERATURE", "0"))
        effective_region = (
            region if region is not None else os.environ.get("AWS_BEDROCK_REGION", "us-east-1")
        )
        return BedrockProvider(
            logger,
            model_name=effective_model,
            region=effective_region,
            temperature=temperature,
            max_tokens=max_tokens,
            api_key=api_key,
        )

    if provider_key == "openrouter":
        from .simple_llm_provider import SimpleLLMProvider

        effective_model = resolved_model or os.environ.get(
            "OPENROUTER_MODEL_NAME", "openai/gpt-6-luna"
        )
        effective_api_key = (
            api_key if api_key is not None else os.environ.get("OPENROUTER_API_KEY", "")
        )
        effective_base_url = base_url if base_url is not None else "https://openrouter.ai/api/v1"
        extra_headers: Dict[str, str] = {}
        site_url = os.environ.get("OPENROUTER_SITE_URL")
        app_title = os.environ.get("OPENROUTER_APP_TITLE")
        if site_url:
            extra_headers["HTTP-Referer"] = site_url
        if app_title:
            extra_headers["X-Title"] = app_title
        return SimpleLLMProvider(
            logger,
            model=effective_model,
            api_key=effective_api_key,
            base_url=effective_base_url,
            extra_headers=extra_headers or None,
        )

    if provider_key == "huggingface":
        from .simple_llm_provider import SimpleLLMProvider

        effective_model = resolved_model or os.environ.get(
            "HF_MODEL_NAME", "zai-org/GLM-5.2:novita"
        )
        effective_api_key = api_key if api_key is not None else os.environ.get("HF_TOKEN", "")
        effective_base_url = (
            base_url if base_url is not None else "https://router.huggingface.co/v1"
        )
        return SimpleLLMProvider(
            logger,
            model=effective_model,
            api_key=effective_api_key,
            base_url=effective_base_url,
        )

    raise ValueError(f"Unsupported provider: {provider_key}")
