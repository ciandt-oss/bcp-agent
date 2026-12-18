"""Integration and concurrency tests for stdio and HTTP MCP servers."""

import asyncio
import json
import logging
import os
import threading
import time
from typing import Any, Dict, List, Tuple
from unittest.mock import patch

import pytest

import run_mcp
import run_mcp_http_server
from src.bcp.pipelines import SUPPORTED_VERSIONS
from src.bcp.simple_llm_provider import SimpleLLMProvider

SAMPLE_STORY = (
    "# User Story: Export Audit Report\n\n"
    "As a compliance analyst, I want to export an audit report in CSV format "
    "so that I can archive monthly findings.\n"
)

OVERRIDE_MARKER = "## Rule Identification and Segmentation (apply BEFORE scoring)"


def _fake_llm_response() -> str:
    return json.dumps(
        {
            "summary": "Synthetic evaluation response",
            "score": 3,
            "scores_extracted": [2],
            "static_elements": ["Export button"],
            "dynamic_elements": [],
            "static_weight": 2,
            "dynamic_weight": 5,
            "dimension_solution_variabilities": 1,
            "dimension_domain_entities": 2,
            "block_a_modified": [],
            "block_b_new": [],
            "dimension_roles_permissions": 1,
            "dimension_background_processes": 0,
            "notification_events": [],
            "audited_entities": [],
            "dimension_quality_attributes": 2,
            "dimension_security_compliance": 1,
            "dimension_user_experience_accessibility": 0,
            "dimension_ilf": 1,
            "dimension_eif": 0,
            "dimension_ei": 2,
            "dimension_eo": 0,
            "dimension_eq": 0,
            "dimension_data_operations": 1,
            "dimension_interface_design": 1,
            "dimension_technical_environment": 0,
            "dimension_architecture": 0,
        }
    )


def _assert_versions_payload(payload: Dict[str, Any]) -> None:
    assert payload["default"] == "13d"
    versions = payload["versions"]
    assert isinstance(versions, list)
    version_names = [entry["version"] for entry in versions]
    assert version_names == list(SUPPORTED_VERSIONS)
    assert len(version_names) == 5

    by_version = {entry["version"]: entry for entry in versions}
    for entry in versions:
        assert "default_model" in entry and entry["default_model"]
        assert "validated_models" in entry and isinstance(entry["validated_models"], list)

    assert by_version["13d"]["default_model"] == "gpt-6-luna"
    assert by_version["13d"]["validated_models"] == [
        "gpt-6-luna",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "amazon.nova-lite",
    ]
    assert by_version["simplified-v2"]["default_model"] == "mistral-small-2503"
    assert by_version["simplified-v1"]["default_model"] == "gpt-4o-mini"
    assert by_version["independent"]["default_model"] == "gpt-4o-mini"
    assert by_version["fp-snap"]["default_model"] == "gpt-4o-mini"


def test_stdio_list_bcp_versions() -> None:
    """Verify run_mcp.list_bcp_versions exposes default 13d and all 5 versions."""
    payload = asyncio.run(run_mcp.list_bcp_versions())
    _assert_versions_payload(payload)


def test_http_list_bcp_versions_and_server_factory() -> None:
    """Verify run_mcp_http_server list_bcp_versions and create_mcp_server factory."""
    payload = asyncio.run(run_mcp_http_server.list_bcp_versions())
    _assert_versions_payload(payload)

    server = run_mcp_http_server.create_mcp_server(logging.getLogger("test_mcp_http"))
    tools = asyncio.run(server.list_tools())
    tool_names = {tool.name for tool in tools}
    assert {"list_bcp_versions", "calculate_bcp"}.issubset(tool_names)

    tool_result = asyncio.run(server.call_tool("list_bcp_versions", {}))
    parsed = json.loads(tool_result.content[0].text)
    _assert_versions_payload(parsed)


@pytest.mark.parametrize("server_mode", ["stdio", "http", "http_factory"])
def test_calculate_bcp_rejects_invalid_version_synchronously(server_mode: str) -> None:
    """Verify invalid BCP versions fail immediately with ValueError before spawning threads."""

    async def _run() -> None:
        with patch("asyncio.to_thread") as mock_to_thread:
            if server_mode == "stdio":
                with pytest.raises(ValueError, match="Unsupported BCP version"):
                    await run_mcp.calculate_bcp(SAMPLE_STORY, version="nonexistent-v9")
            elif server_mode == "http":
                with pytest.raises(ValueError, match="Unsupported BCP version"):
                    await run_mcp_http_server.calculate_bcp(SAMPLE_STORY, version="nonexistent-v9")
            else:
                server = run_mcp_http_server.create_mcp_server(logging.getLogger("test_invalid"))
                tool_fn = server._tool_manager.get_tool("calculate_bcp").fn
                with pytest.raises(ValueError, match="Unsupported BCP version"):
                    await tool_fn(story_content=SAMPLE_STORY, version="nonexistent-v9")
            mock_to_thread.assert_not_called()

    asyncio.run(_run())


@pytest.mark.parametrize("server_mode", ["stdio", "http", "http_factory"])
def test_concurrent_calculate_bcp_isolation_and_non_blocking(server_mode: str) -> None:
    """Verify concurrent MCP calls run off the event loop with zero os.environ mutation."""
    recorded_calls: List[Tuple[str, int, str]] = []
    record_lock = threading.Lock()
    env_before = dict(os.environ)

    def _fake_invoke(self: SimpleLLMProvider, prompt: str) -> str:
        time.sleep(0.015)
        with record_lock:
            recorded_calls.append((self.model_name, threading.get_ident(), prompt))
        return _fake_llm_response()

    async def _run() -> Tuple[Dict[str, Any], Dict[str, Any], int, int]:
        loop_thread_id = threading.get_ident()
        heartbeat_ticks = 0
        stop_heartbeat = asyncio.Event()

        async def _heartbeat() -> None:
            nonlocal heartbeat_ticks
            while not stop_heartbeat.is_set():
                heartbeat_ticks += 1
                await asyncio.sleep(0.005)

        heartbeat_task = asyncio.create_task(_heartbeat())
        try:
            if server_mode == "stdio":
                coro_a = run_mcp.calculate_bcp(
                    story_content=SAMPLE_STORY,
                    provider="openai",
                    version="13d",
                    model_name="gpt-6-luna",
                )
                coro_b = run_mcp.calculate_bcp(
                    story_content=SAMPLE_STORY,
                    provider="openai",
                    version="fp-snap",
                    model_name="llama3.1:8b",
                )
            elif server_mode == "http":
                coro_a = run_mcp_http_server.calculate_bcp(
                    story_content=SAMPLE_STORY,
                    provider="openai",
                    version="13d",
                    model_name="gpt-6-luna",
                    api_key="test-key-a",
                )
                coro_b = run_mcp_http_server.calculate_bcp(
                    story_content=SAMPLE_STORY,
                    provider="openai",
                    version="fp-snap",
                    model_name="llama3.1:8b",
                    api_key="test-key-b",
                )
            else:
                server = run_mcp_http_server.create_mcp_server(logging.getLogger("test_concurrent"))
                tool_fn = server._tool_manager.get_tool("calculate_bcp").fn
                coro_a = tool_fn(
                    story_content=SAMPLE_STORY,
                    provider="openai",
                    version="13d",
                    model_name="gpt-6-luna",
                    api_key="test-key-a",
                )
                coro_b = tool_fn(
                    story_content=SAMPLE_STORY,
                    provider="openai",
                    version="fp-snap",
                    model_name="llama3.1:8b",
                    api_key="test-key-b",
                )

            response_a, response_b = await asyncio.gather(coro_a, coro_b)
        finally:
            stop_heartbeat.set()
            await heartbeat_task

        return response_a, response_b, loop_thread_id, heartbeat_ticks

    with patch.object(SimpleLLMProvider, "invoke", _fake_invoke):
        response_a, response_b, loop_thread_id, heartbeat_ticks = asyncio.run(_run())

    assert dict(os.environ) == env_before

    result_a = response_a["result"]
    assert result_a["version"] == "13d"
    assert result_a["pipeline_id"] == "bcp-calculator-13dimensions-v2"
    assert result_a["model"] == "gpt-6-luna"
    assert result_a["model_validated"] is True
    assert result_a["warnings"] == []
    assert "total_bcp" in result_a
    assert "breakdown" in result_a
    assert "maturity" in result_a
    assert "cells" in result_a

    result_b = response_b["result"]
    assert result_b["version"] == "fp-snap"
    assert result_b["pipeline_id"] == "bcp-calculator-snap-v1"
    assert result_b["model"] == "llama3.1:8b"
    assert result_b["model_validated"] is False
    assert len(result_b["warnings"]) >= 1
    combined_warnings = " ".join(result_b["warnings"]).lower()
    assert "not validated" in combined_warnings
    assert "variation" in combined_warnings

    luna_prompts = [prompt for model, _, prompt in recorded_calls if model == "gpt-6-luna"]
    llama_prompts = [prompt for model, _, prompt in recorded_calls if model == "llama3.1:8b"]
    assert len(luna_prompts) == 14
    assert len(llama_prompts) == 2
    assert any(OVERRIDE_MARKER in prompt for prompt in luna_prompts)

    worker_thread_ids = {thread_id for _, thread_id, _ in recorded_calls}
    assert loop_thread_id not in worker_thread_ids
    assert heartbeat_ticks >= 2


def test_http_per_call_overrides_forwarded_without_env_mutation() -> None:
    """Verify HTTP MCP server maps bedrock and flow-openai overrides without touching os.environ."""
    env_before = dict(os.environ)
    captured_init_kwargs: List[Dict[str, Any]] = []

    class _FakeCalculator:
        def __init__(self, logger: logging.Logger, **kwargs: Any) -> None:
            del logger
            captured_init_kwargs.append(kwargs)

        def calculate_bcp(self, story_content: str) -> Dict[str, Any]:
            return {"story_name": story_content.splitlines()[0], "total_bcp": 5}

    async def _run() -> None:
        with patch.object(run_mcp_http_server, "BCPCalculator", _FakeCalculator):
            await run_mcp_http_server.calculate_bcp(
                story_content=SAMPLE_STORY,
                provider="bedrock",
                version="13d",
                api_key="bedrock-token",
                model_name="amazon.nova-lite",
                flow_base_url="us-west-2",
            )
            await run_mcp_http_server.calculate_bcp(
                story_content=SAMPLE_STORY,
                provider="flow-openai",
                version="simplified-v2",
                model_name="mistral-small-2503",
                flow_client_id="legacy-client-id",
                flow_client_secret="jwt-secret-token",
                flow_base_url="https://flow.example.com/litellm",
                flow_tenant="tenant-a",
                flow_agent="agent-b",
            )

    asyncio.run(_run())

    assert dict(os.environ) == env_before
    assert captured_init_kwargs[0] == {
        "provider_name": "bedrock",
        "version": "13d",
        "model_name": "amazon.nova-lite",
        "api_key": "bedrock-token",
        "base_url": None,
        "flow_tenant": None,
        "flow_agent": None,
        "region": "us-west-2",
    }
    assert captured_init_kwargs[1] == {
        "provider_name": "flow-openai",
        "version": "simplified-v2",
        "model_name": "mistral-small-2503",
        "api_key": "jwt-secret-token",
        "base_url": "https://flow.example.com/litellm",
        "flow_tenant": "tenant-a",
        "flow_agent": "agent-b",
        "region": None,
    }
