import ast
import importlib.util
import io
import json
import logging
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Optional
from urllib.parse import urlparse

import pytest
from fastapi.testclient import TestClient

from src.api.server import app, jobs
from src.bcp.llm_providers import LLMProvider

SKILL_SCRIPT_PATH = (
    Path(__file__).resolve().parents[2]
    / "skills"
    / "bcp-calculator-13d"
    / "scripts"
    / "bcp_calculate_13d.py"
)


def _load_skill_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("bcp_calculate_13d", SKILL_SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _FakeHTTPResponse(io.BytesIO):
    """Context-manager response wrapper mimicking urllib.request.urlopen output."""

    def __enter__(self) -> "_FakeHTTPResponse":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()


class _StubLLMProvider(LLMProvider):
    """Deterministic stub provider returning valid 13-dimension cell outputs."""

    def __init__(self, logger: logging.Logger, model_name: Optional[str] = None) -> None:
        super().__init__(logger)
        self.model_name = model_name or "gpt-6-luna"
        self.temperature = 0.0

    def get_model(self) -> Any:
        raise AssertionError("get_model should not be called when invoke is stubbed")

    def invoke(self, prompt: str) -> str:
        payload = {
            "scores_extracted": [1],
            "static_elements": [],
            "dynamic_elements": [],
            "static_weight": 1,
            "dynamic_weight": 2,
            "dimension_solution_variabilities": 0,
            "dimension_domain_entities": 1,
            "block_a_modified": [],
            "block_b_new": [],
            "dimension_roles_permissions": 0,
            "dimension_background_processes": 0,
            "notification_events": [],
            "audited_entities": [],
            "dimension_quality_attributes": 1,
            "dimension_security_compliance": 0,
            "dimension_user_experience_accessibility": 0,
            "score": 88,
            "classification": "Good",
            "summary": "Deterministic stub evaluation",
            "items": [],
            "reasoning": "Stub reasoning",
            "gaps": [],
            "details": {},
            "complexity_breakdown": {"clarity": 88},
            "invest_breakdown": {"independent": 88},
        }
        return json.dumps(payload)


@pytest.fixture(autouse=True)
def clear_jobs():
    jobs.clear()
    yield
    jobs.clear()


def test_skill_script_uses_stdlib_only():
    source = SKILL_SCRIPT_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported_roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_roots.add(node.module.split(".")[0])
    assert imported_roots.issubset(sys.stdlib_module_names)


def test_allowed_providers_supports_all_six_providers():
    skill = _load_skill_module()
    assert set(skill.ALLOWED_PROVIDERS) == {
        "openai",
        "claude",
        "flow-openai",
        "bedrock",
        "openrouter",
        "huggingface",
    }


def test_submit_job_always_sends_version_13d_without_model_name(monkeypatch):
    skill = _load_skill_module()
    captured: dict[str, Any] = {}

    def fake_urlopen(req: Any, timeout: int = 30) -> _FakeHTTPResponse:
        captured["url"] = req.full_url
        captured["body"] = json.loads(req.data.decode("utf-8"))
        return _FakeHTTPResponse(json.dumps({"job_id": "job-123"}).encode("utf-8"))

    monkeypatch.setattr(skill.urllib.request, "urlopen", fake_urlopen)

    resp = skill._submit_job("http://127.0.0.1:8000", "Story body", "openai")
    assert resp == {"job_id": "job-123"}
    assert captured["url"] == "http://127.0.0.1:8000/calculate"
    assert captured["body"] == {
        "content": "Story body",
        "provider": "openai",
        "version": "13d",
    }
    assert "model_name" not in captured["body"]


def test_submit_job_sends_version_13d_and_optional_model_name(monkeypatch):
    skill = _load_skill_module()
    captured: dict[str, Any] = {}

    def fake_urlopen(req: Any, timeout: int = 30) -> _FakeHTTPResponse:
        captured["body"] = json.loads(req.data.decode("utf-8"))
        return _FakeHTTPResponse(json.dumps({"job_id": "job-456"}).encode("utf-8"))

    monkeypatch.setattr(skill.urllib.request, "urlopen", fake_urlopen)

    resp = skill._submit_job(
        "http://127.0.0.1:8000",
        "Story body",
        "claude",
        model_name="claude-sonnet-4-6",
    )
    assert resp == {"job_id": "job-456"}
    assert captured["body"] == {
        "content": "Story body",
        "provider": "claude",
        "version": "13d",
        "model_name": "claude-sonnet-4-6",
    }


def test_calculate_bcp_13d_forces_13d_and_propagates_model_and_warnings(monkeypatch):
    skill = _load_skill_module()
    monkeypatch.setenv("BCP_VERSION", "simplified-v2")

    def fake_get_provider(
        provider_name: str,
        logger: logging.Logger,
        model_name: Optional[str] = None,
        **kwargs: Any,
    ) -> LLMProvider:
        return _StubLLMProvider(logger, model_name=model_name)

    monkeypatch.setattr("src.bcp.prompt_handler.get_provider", fake_get_provider)

    client = TestClient(app)
    posted_payloads: list[dict[str, Any]] = []

    def bridged_urlopen(req: Any, timeout: int = 30) -> _FakeHTTPResponse:
        parsed = urlparse(req.full_url)
        method = req.get_method()
        if method == "POST":
            body = json.loads(req.data.decode("utf-8"))
            posted_payloads.append(body)
            response = client.post(parsed.path, json=body)
        else:
            response = client.get(parsed.path)
        assert response.status_code == 200
        return _FakeHTTPResponse(response.content)

    monkeypatch.setattr(skill.urllib.request, "urlopen", bridged_urlopen)

    result = skill.calculate_bcp_13d(
        content="# Checkout Story\nUsers complete checkout with validation.",
        provider="claude",
        base_url="http://127.0.0.1:8000",
        model_name="claude-sonnet-4-6",
    )

    assert len(posted_payloads) == 1
    assert posted_payloads[0]["version"] == "13d"
    assert posted_payloads[0]["model_name"] == "claude-sonnet-4-6"

    assert result["bcp_total"] > 0
    assert result["story_name"] == "# Checkout Story"
    assert result["model"] == "claude-sonnet-4-6"
    assert result["model_validated"] is False
    assert isinstance(result["warnings"], list) and len(result["warnings"]) >= 1
    assert "not validated" in result["warnings"][0].lower()
    assert result["cms"]["score"] == 88
    assert result["ims"]["score"] == 88
    assert len(result["functional_dimensions"]) == 10
    assert len(result["nfr_dimensions"]) == 3
    assert result["has_failures"] is False


def test_parse_response_defaults_model_and_warnings_when_absent():
    skill = _load_skill_module()
    parsed = skill._parse_response({"total_bcp": 4, "story_name": "Legacy", "cells": {}})
    assert parsed["bcp_total"] == 4
    assert parsed["model"] == ""
    assert parsed["model_validated"] is True
    assert parsed["warnings"] == []


def test_cli_passes_model_flag_to_calculate_bcp_13d(monkeypatch, capsys):
    skill = _load_skill_module()
    captured: dict[str, Any] = {}

    def fake_calculate(
        content: str,
        provider: str = "openai",
        base_url: str = skill.DEFAULT_BASE_URL,
        model_name: Optional[str] = None,
    ) -> dict[str, Any]:
        captured["content"] = content
        captured["provider"] = provider
        captured["base_url"] = base_url
        captured["model_name"] = model_name
        return {
            "bcp_total": 3,
            "story_name": "T",
            "model": model_name or "",
            "model_validated": True,
            "warnings": [],
            "has_failures": False,
        }

    monkeypatch.setattr(skill, "calculate_bcp_13d", fake_calculate)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "bcp_calculate_13d.py",
            "--title",
            "T",
            "--description",
            "D",
            "--provider",
            "bedrock",
            "--model",
            "amazon.nova-lite",
        ],
    )

    skill.main()
    stdout_payload = json.loads(capsys.readouterr().out)
    assert captured["provider"] == "bedrock"
    assert captured["model_name"] == "amazon.nova-lite"
    assert stdout_payload["model"] == "amazon.nova-lite"
    assert stdout_payload["model_validated"] is True
