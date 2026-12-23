import json
import logging
from unittest.mock import MagicMock, patch

import pytest
from langchain_core.messages import HumanMessage

from bcp.llm_providers import (
    ClaudeProvider,
    FlowLiteLLMChatModel,
    FlowLiteLLMProvider,
    OpenAIProvider,
    build_spend_logs_metadata,
    get_provider,
)
from bcp.logger import setup_logger
from bcp.simple_llm_provider import SimpleLLMProvider


@pytest.fixture
def logger():
    return setup_logger(logging.DEBUG)


def test_get_provider_basic(logger):
    p = get_provider("openai", logger)
    assert isinstance(p, SimpleLLMProvider)
    p = get_provider("claude", logger)
    assert isinstance(p, ClaudeProvider)


def test_get_provider_flow_mapping(logger, monkeypatch):
    constructed = {"flow_openai": False}

    class DummyFlowProvider(FlowLiteLLMProvider):
        def __init__(self, *a, **kw):
            constructed["flow_openai"] = True

    monkeypatch.setattr("bcp.llm_providers.FlowLiteLLMProvider", DummyFlowProvider)

    p = get_provider("flow-openai", logger)
    assert constructed["flow_openai"] is True


def test_flow_litellm_requires_jwt_token(logger, monkeypatch):
    monkeypatch.delenv("FLOW_LITELLM_TOKEN_JWT", raising=False)
    with pytest.raises(RuntimeError, match="FLOW_LITELLM_TOKEN_JWT"):
        FlowLiteLLMProvider(logger)


def test_flow_litellm_uses_jwt_token(logger, monkeypatch):
    monkeypatch.setenv("FLOW_LITELLM_TOKEN_JWT", "my-jwt-token")
    monkeypatch.setenv("FLOW_LLM_LITE_HOST", "https://example.com/flow-litellm")
    provider = FlowLiteLLMProvider(logger)
    assert provider.api_key == "my-jwt-token"


# --- FlowLiteLLMChatModel tests ---


def test_flow_litellm_chat_model_llm_type():
    model = FlowLiteLLMChatModel(
        base_url="https://example.com/flow-litellm",
        flow_tenant="test-tenant",
        flow_agent="test-agent",
        model_name="gpt-6-luna",
        temperature=0,
        max_tokens=4096,
        api_key="test-token",
    )
    assert model._llm_type() == "flow-litellm"


@patch("bcp.llm_providers.requests.post")
def test_flow_litellm_url_has_no_openai_prefix(mock_post):
    mock_response = MagicMock()
    mock_response.json.return_value = {"choices": [{"message": {"content": "test response"}}]}
    mock_response.raise_for_status = MagicMock()
    mock_post.return_value = mock_response

    model = FlowLiteLLMChatModel(
        base_url="https://example.com/flow-litellm",
        flow_tenant="test-tenant",
        flow_agent="test-agent",
        model_name="gpt-6-luna",
        temperature=0,
        max_tokens=4096,
        api_key="test-token",
    )
    model._generate([HumanMessage(content="hello")])

    call_args = mock_post.call_args
    url = call_args[0][0]
    assert "/v1/chat/completions" in url
    assert "/v1/openai" not in url


@patch("bcp.llm_providers.requests.post")
def test_flow_litellm_uses_authorization_bearer(mock_post):
    mock_response = MagicMock()
    mock_response.json.return_value = {"choices": [{"message": {"content": "test response"}}]}
    mock_response.raise_for_status = MagicMock()
    mock_post.return_value = mock_response

    model = FlowLiteLLMChatModel(
        base_url="https://example.com/flow-litellm",
        flow_tenant="test-tenant",
        flow_agent="test-agent",
        model_name="gpt-6-luna",
        temperature=0,
        max_tokens=4096,
        api_key="my-jwt-token",
    )
    model._generate([HumanMessage(content="hello")])

    call_args = mock_post.call_args
    headers = call_args[1]["headers"]
    assert headers.get("Authorization") == "Bearer my-jwt-token"
    assert "FlowToken" not in headers


@patch("bcp.llm_providers.requests.post")
def test_flow_litellm_includes_flow_channel(mock_post):
    mock_response = MagicMock()
    mock_response.json.return_value = {"choices": [{"message": {"content": "test response"}}]}
    mock_response.raise_for_status = MagicMock()
    mock_post.return_value = mock_response

    model = FlowLiteLLMChatModel(
        base_url="https://example.com/flow-litellm",
        flow_tenant="test-tenant",
        flow_agent="test-agent",
        model_name="gpt-6-luna",
        temperature=0,
        max_tokens=4096,
        api_key="test-token",
    )
    model._generate([HumanMessage(content="hello")])

    call_args = mock_post.call_args
    headers = call_args[1]["headers"]
    assert headers.get("FlowChannel") == "bcp"


@patch("bcp.llm_providers.requests.post")
def test_flow_litellm_payload_includes_model(mock_post):
    mock_response = MagicMock()
    mock_response.json.return_value = {"choices": [{"message": {"content": "test response"}}]}
    mock_response.raise_for_status = MagicMock()
    mock_post.return_value = mock_response

    model = FlowLiteLLMChatModel(
        base_url="https://example.com/flow-litellm",
        flow_tenant="test-tenant",
        flow_agent="test-agent",
        model_name="gpt-6-luna",
        temperature=0,
        max_tokens=4096,
        api_key="test-token",
    )
    model._generate([HumanMessage(content="hello")])

    call_args = mock_post.call_args
    payload = call_args[1]["json"]
    assert payload["model"] == "gpt-6-luna"


@patch("bcp.llm_providers.requests.post")
def test_flow_litellm_payload_omits_temperature_for_gpt5(mock_post):
    mock_response = MagicMock()
    mock_response.json.return_value = {"choices": [{"message": {"content": "test response"}}]}
    mock_response.raise_for_status = MagicMock()
    mock_post.return_value = mock_response

    model = FlowLiteLLMChatModel(
        base_url="https://example.com/flow-litellm",
        flow_tenant="test-tenant",
        flow_agent="test-agent",
        model_name="gpt-5-nano",
        temperature=0,
        max_tokens=4096,
        api_key="test-token",
    )
    model._generate([HumanMessage(content="hello")])

    call_args = mock_post.call_args
    payload = call_args[1]["json"]
    assert payload["reasoning_effort"] == "none"
    assert payload["temperature"] == 0
    assert payload["max_completion_tokens"] == 4096
    assert "max_tokens" not in payload
    assert payload["model"] == "gpt-5-nano"


@patch("bcp.llm_providers.requests.post")
def test_flow_litellm_payload_includes_temperature_for_non_reasoning(mock_post):
    mock_response = MagicMock()
    mock_response.json.return_value = {"choices": [{"message": {"content": "test response"}}]}
    mock_response.raise_for_status = MagicMock()
    mock_post.return_value = mock_response

    model = FlowLiteLLMChatModel(
        base_url="https://example.com/flow-litellm",
        flow_tenant="test-tenant",
        flow_agent="test-agent",
        model_name="gpt-4o",
        temperature=0,
        max_tokens=4096,
        api_key="test-token",
    )
    model._generate([HumanMessage(content="hello")])

    call_args = mock_post.call_args
    payload = call_args[1]["json"]
    assert payload["temperature"] == 0
    assert payload["max_tokens"] == 4096


@patch("bcp.llm_providers.requests.post")
def test_flow_litellm_payload_omits_temperature_for_gpt6(mock_post):
    mock_response = MagicMock()
    mock_response.json.return_value = {"choices": [{"message": {"content": "test response"}}]}
    mock_response.raise_for_status = MagicMock()
    mock_post.return_value = mock_response

    model = FlowLiteLLMChatModel(
        base_url="https://example.com/flow-litellm",
        flow_tenant="test-tenant",
        flow_agent="test-agent",
        model_name="gpt-6-luna",
        temperature=0,
        max_tokens=4096,
        api_key="test-token",
    )
    model._generate([HumanMessage(content="hello")])

    call_args = mock_post.call_args
    payload = call_args[1]["json"]
    assert payload["reasoning_effort"] == "none"
    assert payload["temperature"] == 0
    assert payload["max_completion_tokens"] == 4096
    assert "max_tokens" not in payload
    assert payload["model"] == "gpt-6-luna"


@patch("bcp.llm_providers.requests.post")
def test_flow_litellm_includes_flow_headers(mock_post):
    mock_response = MagicMock()
    mock_response.json.return_value = {"choices": [{"message": {"content": "test response"}}]}
    mock_response.raise_for_status = MagicMock()
    mock_post.return_value = mock_response

    model = FlowLiteLLMChatModel(
        base_url="https://example.com/flow-litellm",
        flow_tenant="my-tenant",
        flow_agent="my-agent",
        model_name="gpt-6-luna",
        temperature=0,
        max_tokens=4096,
        api_key="test-token",
    )
    model._generate([HumanMessage(content="hello")])

    call_args = mock_post.call_args
    headers = call_args[1]["headers"]
    assert headers["FlowTenant"] == "my-tenant"
    assert headers["FlowAgent"] == "my-agent"


@patch("bcp.llm_providers.requests.post")
def test_flow_litellm_includes_ident_headers(mock_post):
    mock_response = MagicMock()
    mock_response.json.return_value = {"choices": [{"message": {"content": "test response"}}]}
    mock_response.raise_for_status = MagicMock()
    mock_post.return_value = mock_response

    model = FlowLiteLLMChatModel(
        base_url="https://example.com/flow-litellm",
        flow_tenant="my-tenant",
        flow_agent="my-agent",
        model_name="gpt-6-luna",
        temperature=0,
        max_tokens=4096,
        api_key="test-token",
    )
    model._generate([HumanMessage(content="hello")])

    headers = mock_post.call_args[1]["headers"]
    assert headers["User-Agent"] == "bcp-oss/bcp-calculator-13dimensions"
    metadata = json.loads(headers["x-litellm-spend-logs-metadata"])
    assert metadata["agent_name"] == "bcp-calculator-13dimensions"
    assert metadata["agent_id"] == "046c72fe-99ed-4373-a71e-4a5587345a71"
    assert metadata["engine"] == "bcp-oss"
    assert metadata["additional_info"]["provider"] == "flow-openai"
    assert metadata["additional_info"]["model"] == "gpt-6-luna"


@patch("bcp.llm_providers.requests.post")
def test_flow_litellm_400_fallback_keeps_ident_headers(mock_post):
    responses = []

    def respond(*args, **kwargs):
        if len(responses) == 0:
            bad = MagicMock()
            bad.status_code = 400
            bad.text = '{"error": "reasoning_effort none not supported"}'
            responses.append(bad)
            return bad
        good = MagicMock()
        good.status_code = 200
        good.json.return_value = {"choices": [{"message": {"content": "ok"}}]}
        good.raise_for_status = MagicMock()
        responses.append(good)
        return good

    mock_post.side_effect = respond

    model = FlowLiteLLMChatModel(
        base_url="https://example.com/flow-litellm",
        flow_tenant="my-tenant",
        flow_agent="my-agent",
        model_name="gpt-6-astra",
        temperature=0,
        max_tokens=4096,
        api_key="test-token",
    )
    model._generate([HumanMessage(content="hello")])

    assert mock_post.call_count == 2
    first_headers = mock_post.call_args_list[0][1]["headers"]
    retry_headers = mock_post.call_args_list[1][1]["headers"]
    for headers in (first_headers, retry_headers):
        assert headers["User-Agent"] == "bcp-oss/bcp-calculator-13dimensions"
        metadata = json.loads(headers["x-litellm-spend-logs-metadata"])
        assert metadata["agent_id"] == "046c72fe-99ed-4373-a71e-4a5587345a71"
        assert metadata["engine"] == "bcp-oss"
    assert (
        first_headers["x-litellm-spend-logs-metadata"]
        == retry_headers["x-litellm-spend-logs-metadata"]
    )


def test_build_spend_logs_metadata_encodes_values():
    header = build_spend_logs_metadata(
        agent_name="Agência Tést",
        agent_id="046c72fe-99ed-4373-a71e-4a5587345a71",
        engine="bcp-oss",
        additional_info={"model": "gpt-6-luna"},
    )
    assert "\n" not in header
    metadata = json.loads(header)
    assert metadata["agent_name"] == "Ag%C3%AAncia%20T%C3%A9st"
    assert metadata["additional_info"]["model"] == "gpt-6-luna"


# --- 400 fallback for reasoning models that don't support reasoning_effort="none" ---


@patch("bcp.llm_providers.requests.post")
def test_flow_litellm_400_fallback_removes_reasoning_effort_and_temperature(mock_post):
    """When a reasoning model rejects reasoning_effort='none' with HTTP 400, the retry
    should remove reasoning_effort, temperature, and revert max_completion_tokens to max_tokens."""
    import copy

    # Capture payloads at call time (the code mutates the dict in-place for retry)
    captured_payloads = []

    def capture_and_respond(*args, **kwargs):
        captured_payloads.append(copy.deepcopy(kwargs.get("json", {})))
        call_index = len(captured_payloads) - 1
        if call_index == 0:
            bad_response = MagicMock()
            bad_response.status_code = 400
            bad_response.text = '{"error": "reasoning_effort none not supported"}'
            return bad_response
        else:
            good_response = MagicMock()
            good_response.status_code = 200
            good_response.json.return_value = {
                "choices": [{"message": {"content": "test response"}}]
            }
            good_response.raise_for_status = MagicMock()
            return good_response

    mock_post.side_effect = capture_and_respond

    model = FlowLiteLLMChatModel(
        base_url="https://example.com/flow-litellm",
        flow_tenant="test-tenant",
        flow_agent="test-agent",
        model_name="gpt-6-astra",
        temperature=0,
        max_tokens=4096,
        api_key="test-token",
    )
    model._generate([HumanMessage(content="hello")])

    # Verify two calls were made
    assert len(captured_payloads) == 2

    # First call should have reasoning_effort, temperature, max_completion_tokens
    first_payload = captured_payloads[0]
    assert first_payload["reasoning_effort"] == "none"
    assert first_payload["temperature"] == 0
    assert first_payload["max_completion_tokens"] == 4096

    # Second call (retry) should NOT have reasoning_effort or temperature,
    # and max_completion_tokens should be reverted to max_tokens
    second_payload = captured_payloads[1]
    assert "reasoning_effort" not in second_payload
    assert "temperature" not in second_payload
    assert "max_completion_tokens" not in second_payload
    assert second_payload["max_tokens"] == 4096


def test_all_providers_expose_model_name_and_temperature(logger, monkeypatch):
    import os

    from bcp.bedrock_provider import BedrockProvider

    monkeypatch.setenv("FLOW_LITELLM_TOKEN_JWT", "jwt-token")
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-key")
    monkeypatch.setenv("HF_TOKEN", "hf-key")
    monkeypatch.delenv("OPENAI_MODEL_NAME", raising=False)
    monkeypatch.delenv("ANTHROPIC_MODEL_NAME", raising=False)
    monkeypatch.delenv("FLOW_LITELLM_MODEL_NAME", raising=False)
    monkeypatch.delenv("FLOW_MODEL_NAME", raising=False)
    monkeypatch.delenv("FLOW_BEDROCK_MODEL_NAME", raising=False)
    monkeypatch.delenv("OPENROUTER_MODEL_NAME", raising=False)
    monkeypatch.delenv("HF_MODEL_NAME", raising=False)

    expected = [
        ("openai", SimpleLLMProvider, "gpt-6-luna"),
        ("claude", ClaudeProvider, "claude-sonnet-4-6"),
        ("flow-openai", FlowLiteLLMProvider, "gpt-6-luna"),
        ("bedrock", BedrockProvider, "openai.gpt-5.6-luna"),
        ("openrouter", SimpleLLMProvider, "openai/gpt-6-luna"),
        ("huggingface", SimpleLLMProvider, "zai-org/GLM-5.2:novita"),
    ]
    for provider_key, provider_cls, expected_model in expected:
        provider = get_provider(provider_key, logger)
        assert isinstance(provider, provider_cls)
        assert provider.model_name == expected_model
        assert provider.temperature == 0

    langchain_openai = OpenAIProvider(logger)
    assert langchain_openai.model_name == "gpt-6-luna"
    assert langchain_openai.temperature == 0
    assert os.environ.get("FLOW_LITELLM_TOKEN_JWT") == "jwt-token"


def test_get_provider_per_call_overrides_do_not_mutate_env(logger, monkeypatch):
    import os

    from bcp.bedrock_provider import BedrockProvider

    monkeypatch.setenv("OPENAI_MODEL_NAME", "env-openai-model")
    monkeypatch.setenv("OPENAI_API_KEY", "env-openai-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://env-openai.local/v1")
    monkeypatch.setenv("ANTHROPIC_MODEL_NAME", "env-claude-model")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://env-claude.local")
    monkeypatch.setenv("FLOW_LITELLM_MODEL_NAME", "env-flow-model")
    monkeypatch.setenv("FLOW_LITELLM_TOKEN_JWT", "env-flow-jwt")
    monkeypatch.setenv("FLOW_LLM_LITE_HOST", "https://env-flow.local")
    monkeypatch.setenv("FLOW_TENANT", "env-tenant")
    monkeypatch.setenv("FLOW_AGENT", "env-agent")
    monkeypatch.setenv("FLOW_BEDROCK_MODEL_NAME", "env-bedrock-model")
    monkeypatch.setenv("AWS_BEDROCK_REGION", "us-east-1")
    monkeypatch.setenv("AWS_BEARER_TOKEN_BEDROCK", "env-bedrock-token")
    monkeypatch.setenv("OPENROUTER_MODEL_NAME", "env-or-model")
    monkeypatch.setenv("OPENROUTER_API_KEY", "env-or-key")
    monkeypatch.setenv("HF_MODEL_NAME", "env-hf-model")
    monkeypatch.setenv("HF_TOKEN", "env-hf-key")

    env_snapshot = dict(os.environ)

    p_openai = get_provider(
        "openai",
        logger,
        model_name="gemini-3.5-flash-lite",
        api_key="call-openai-key",
        base_url="https://call-openai.local/v1",
    )
    assert isinstance(p_openai, SimpleLLMProvider)
    assert p_openai.model == "gemini-3.5-flash-lite"
    assert p_openai.model_name == "gemini-3.5-flash-lite"
    assert p_openai.api_key == "call-openai-key"
    assert p_openai.base_url == "https://call-openai.local/v1"

    p_claude = get_provider(
        "claude",
        logger,
        model_name="claude-haiku-4-5",
        api_key="call-claude-key",
        base_url="https://call-claude.local",
    )
    assert isinstance(p_claude, ClaudeProvider)
    assert p_claude.model_name == "claude-haiku-4-5"
    assert p_claude.api_key == "call-claude-key"
    assert p_claude.base_url == "https://call-claude.local"

    p_flow = get_provider(
        "flow-openai",
        logger,
        model_name="gemini-3.1-flash-lite",
        api_key="call-flow-jwt",
        base_url="https://call-flow.local",
        flow_tenant="call-tenant",
        flow_agent="call-agent",
    )
    assert isinstance(p_flow, FlowLiteLLMProvider)
    assert p_flow.model_name == "gemini-3.1-flash-lite"
    assert p_flow.api_key == "call-flow-jwt"
    assert p_flow.base_url == "https://call-flow.local"
    assert p_flow.flow_tenant == "call-tenant"
    assert p_flow.flow_agent == "call-agent"

    p_bedrock = get_provider(
        "bedrock",
        logger,
        model_name="us.amazon.nova-lite-v1:0",
        region="eu-west-1",
        api_key="call-bedrock-token",
    )
    assert isinstance(p_bedrock, BedrockProvider)
    assert p_bedrock.model_name == "us.amazon.nova-lite-v1:0"
    assert p_bedrock.region == "eu-west-1"
    assert p_bedrock._get_token() == "call-bedrock-token"

    p_or = get_provider(
        "openrouter",
        logger,
        model_name="google/gemini-3.5-flash-lite",
        api_key="call-or-key",
        base_url="https://call-or.local/v1",
    )
    assert isinstance(p_or, SimpleLLMProvider)
    assert p_or.model == "google/gemini-3.5-flash-lite"
    assert p_or.model_name == "google/gemini-3.5-flash-lite"
    assert p_or.api_key == "call-or-key"
    assert p_or.base_url == "https://call-or.local/v1"

    p_hf = get_provider(
        "huggingface",
        logger,
        model_name="amazon/nova-lite",
        api_key="call-hf-key",
        base_url="https://call-hf.local/v1",
    )
    assert isinstance(p_hf, SimpleLLMProvider)
    assert p_hf.model == "amazon/nova-lite"
    assert p_hf.model_name == "amazon/nova-lite"
    assert p_hf.api_key == "call-hf-key"
    assert p_hf.base_url == "https://call-hf.local/v1"

    assert dict(os.environ) == env_snapshot


@patch("bcp.llm_providers.ChatAnthropic")
def test_claude_provider_passes_api_key_and_base_url_to_chat_anthropic(mock_chat_anthropic, logger):
    provider = ClaudeProvider(
        logger,
        model_name="claude-sonnet-4-6",
        api_key="sk-ant-override",
        base_url="https://anthropic-proxy.local",
    )
    provider.get_model()
    kwargs = mock_chat_anthropic.call_args.kwargs
    assert kwargs["api_key"] == "sk-ant-override"
    assert kwargs["anthropic_api_url"] == "https://anthropic-proxy.local"
    assert kwargs["model"] == "claude-sonnet-4-6"
    assert kwargs["temperature"] == 0


@patch("bcp.llm_providers.requests.post")
def test_flow_litellm_unrelated_400_does_not_retry(mock_post):
    bad_response = MagicMock()
    bad_response.status_code = 400
    bad_response.text = '{"error": "context_length_exceeded"}'
    bad_response.raise_for_status.side_effect = RuntimeError("400 Bad Request")
    mock_post.return_value = bad_response

    model = FlowLiteLLMChatModel(
        base_url="https://example.com/flow-litellm",
        flow_tenant="test-tenant",
        flow_agent="test-agent",
        model_name="gpt-6-luna",
        temperature=0,
        max_tokens=4096,
        api_key="test-token",
    )
    with pytest.raises(RuntimeError, match="400 Bad Request"):
        model._generate([HumanMessage(content="hello")])

    assert mock_post.call_count == 1


@patch("bcp.llm_providers.requests.post")
def test_flow_litellm_reasoning_400_then_400_retries_once_and_propagates(mock_post):
    bad_response = MagicMock()
    bad_response.status_code = 400
    bad_response.text = '{"error": "reasoning_effort none not supported"}'
    bad_response.raise_for_status.side_effect = RuntimeError("400 Bad Request")
    mock_post.return_value = bad_response

    model = FlowLiteLLMChatModel(
        base_url="https://example.com/flow-litellm",
        flow_tenant="test-tenant",
        flow_agent="test-agent",
        model_name="gpt-6-astra",
        temperature=0,
        max_tokens=4096,
        api_key="test-token",
    )
    with pytest.raises(RuntimeError, match="400 Bad Request"):
        model._generate([HumanMessage(content="hello")])

    assert mock_post.call_count == 2
