import json
import logging
from typing import Any, Optional

import pytest
from fastapi.testclient import TestClient

from bcp.logger import setup_logger
from src.api.server import app, jobs, process_bcp_calculation
from src.bcp.llm_providers import LLMProvider


@pytest.fixture(autouse=True)
def clear_jobs():
    jobs.clear()
    yield
    jobs.clear()


def test_root():
    client = TestClient(app)
    resp = client.get("/")
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "BCP Calculator API"


def test_calculate_and_status(monkeypatch):
    client = TestClient(app)

    def fake_process(job_id: str, story_content: str, provider: str):
        jobs[job_id] = {
            "status": "completed",
            "result": {"story_name": "X", "total_bcp": 1, "breakdown": {}},
        }

    monkeypatch.setattr("src.api.server.process_bcp_calculation", fake_process)

    resp = client.post("/calculate", json={"content": "A", "provider": "openai"})
    assert resp.status_code == 200
    job_id = resp.json()["job_id"]

    status = client.get(f"/status/{job_id}")
    assert status.status_code == 200
    data = status.json()
    assert data["status"] == "completed"
    assert data["result"]["total_bcp"] == 1


class _StubLLMProvider(LLMProvider):
    """Deterministic stub provider used to exercise real BCPCalculator governance flows."""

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
            "score": 85,
            "classification": "Good",
            "summary": "Deterministic stub evaluation",
            "items": [],
            "reasoning": "Stub reasoning",
            "gaps": [],
            "details": {},
            "complexity_breakdown": {},
            "invest_breakdown": {},
        }
        return json.dumps(payload)


def test_get_versions_lists_all_five_pipelines_without_llm(monkeypatch):
    def fail_if_called(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("LLM provider must not be invoked by GET /versions")

    monkeypatch.setattr("src.bcp.prompt_handler.get_provider", fail_if_called)
    monkeypatch.setattr("src.bcp.llm_providers.get_provider", fail_if_called)

    client = TestClient(app)
    resp = client.get("/versions")
    assert resp.status_code == 200
    data = resp.json()
    assert data["default"] == "13d"

    versions = data["versions"]
    assert [item["version"] for item in versions] == [
        "13d",
        "simplified-v2",
        "simplified-v1",
        "independent",
        "fp-snap",
    ]
    for item in versions:
        assert "default_model" in item and item["default_model"]
        assert "validated_models" in item and isinstance(item["validated_models"], list)
        assert "pipeline_id" in item and item["pipeline_id"]
        assert "cell_count" in item and item["cell_count"] > 0

    entry_13d = next(item for item in versions if item["version"] == "13d")
    assert entry_13d["default_model"] == "gpt-6-luna"
    assert len(entry_13d["validated_models"]) == 4
    assert set(entry_13d["validated_models"]) == {
        "gpt-6-luna",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "amazon.nova-lite",
    }


def test_calculate_invalid_version_returns_400_with_no_orphan_job():
    client = TestClient(app)
    resp = client.post(
        "/calculate",
        json={"content": "Story content", "provider": "openai", "version": "unknown-v99"},
    )
    assert resp.status_code == 400
    detail = resp.json()["detail"]
    for supported in ("13d", "simplified-v2", "simplified-v1", "independent", "fp-snap"):
        assert supported in detail
    assert len(jobs) == 0


def test_calculate_omitted_version_with_invalid_env_returns_400_and_no_job(monkeypatch):
    monkeypatch.setenv("BCP_VERSION", "v-invalid")
    client = TestClient(app)
    resp = client.post("/calculate", json={"content": "Story content", "provider": "openai"})
    assert resp.status_code == 400
    detail = resp.json()["detail"]
    assert "v-invalid" in detail
    for supported in ("13d", "simplified-v2", "simplified-v1", "independent", "fp-snap"):
        assert supported in detail
    assert len(jobs) == 0


def test_calculate_with_validated_model_completes_without_warnings(monkeypatch):
    def fake_get_provider(
        provider_name: str,
        logger: logging.Logger,
        model_name: Optional[str] = None,
        **kwargs: Any,
    ) -> LLMProvider:
        return _StubLLMProvider(logger, model_name=model_name)

    monkeypatch.setattr("src.bcp.prompt_handler.get_provider", fake_get_provider)

    client = TestClient(app)
    resp = client.post(
        "/calculate",
        json={
            "content": "# User Login\nUsers authenticate with email and password.",
            "provider": "openai",
            "version": "13d",
            "model_name": "gemini-3.5-flash-lite",
        },
    )
    assert resp.status_code == 200
    job_id = resp.json()["job_id"]

    status_resp = client.get(f"/status/{job_id}")
    assert status_resp.status_code == 200
    data = status_resp.json()
    assert data["status"] == "completed"
    assert data["warnings"] == []
    assert data["error"] is None
    assert data["result"]["version"] == "13d"
    assert data["result"]["model"] == "gemini-3.5-flash-lite"
    assert data["result"]["model_validated"] is True
    assert data["result"]["warnings"] == []


def test_calculate_with_unvalidated_model_completes_with_warnings(monkeypatch):
    def fake_get_provider(
        provider_name: str,
        logger: logging.Logger,
        model_name: Optional[str] = None,
        **kwargs: Any,
    ) -> LLMProvider:
        return _StubLLMProvider(logger, model_name=model_name)

    monkeypatch.setattr("src.bcp.prompt_handler.get_provider", fake_get_provider)

    client = TestClient(app)
    resp = client.post(
        "/calculate",
        json={
            "content": "# User Login\nUsers authenticate with email and password.",
            "provider": "claude",
            "version": "13d",
            "model_name": "claude-sonnet-4-6",
        },
    )
    assert resp.status_code == 200
    job_id = resp.json()["job_id"]

    status_resp = client.get(f"/status/{job_id}")
    assert status_resp.status_code == 200
    data = status_resp.json()
    assert data["status"] == "completed"
    assert data["result"]["model"] == "claude-sonnet-4-6"
    assert data["result"]["model_validated"] is False
    assert isinstance(data["warnings"], list) and len(data["warnings"]) >= 1
    assert data["warnings"] == data["result"]["warnings"]
    warning_text = " ".join(data["warnings"]).lower()
    assert "claude-sonnet-4-6" in warning_text
    assert "not validated" in warning_text
    assert "variation" in warning_text


def test_get_status_unknown_job_returns_404():
    client = TestClient(app)
    resp = client.get("/status/does-not-exist")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Job not found"


def test_process_bcp_calculation_failure_sets_failed_status_and_error(monkeypatch):
    def failing_calculator(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("Upstream provider unavailable")

    monkeypatch.setattr("src.api.server.BCPCalculator", failing_calculator)

    jobs["job-fail-1"] = {"status": "pending", "result": None}
    process_bcp_calculation(
        job_id="job-fail-1",
        story_content="Story content",
        provider="openai",
        version="13d",
        model_name="gpt-6-luna",
    )

    client = TestClient(app)
    status_resp = client.get("/status/job-fail-1")
    assert status_resp.status_code == 200
    data = status_resp.json()
    assert data["status"] == "failed"
    assert data["error"] == "Upstream provider unavailable"
    assert data["result"] is None


def test_calculate_rejects_empty_and_oversized_content():
    from src.api.models import MAX_STORY_CONTENT_LENGTH

    client = TestClient(app)
    empty_resp = client.post("/calculate", json={"content": "", "provider": "openai"})
    assert empty_resp.status_code == 422
    assert len(jobs) == 0

    oversized_resp = client.post(
        "/calculate",
        json={"content": "x" * (MAX_STORY_CONTENT_LENGTH + 1), "provider": "openai"},
    )
    assert oversized_resp.status_code == 422
    assert len(jobs) == 0


def test_calculate_evicts_oldest_jobs_when_max_stored_jobs_reached(monkeypatch):
    monkeypatch.setenv("BCP_MAX_JOBS", "2")

    def fake_process(job_id: str, story_content: str, provider: str) -> None:
        jobs[job_id] = {"status": "completed", "result": {"total_bcp": 1}, "warnings": []}

    monkeypatch.setattr("src.api.server.process_bcp_calculation", fake_process)
    client = TestClient(app)

    r1 = client.post("/calculate", json={"content": "Story 1", "provider": "openai"})
    r2 = client.post("/calculate", json={"content": "Story 2", "provider": "openai"})
    r3 = client.post("/calculate", json={"content": "Story 3", "provider": "openai"})

    id1, id2, id3 = r1.json()["job_id"], r2.json()["job_id"], r3.json()["job_id"]
    assert len(jobs) == 2
    assert id1 not in jobs
    assert id2 in jobs
    assert id3 in jobs

    monkeypatch.setenv("BCP_MAX_JOBS", "invalid")
    from src.api.server import DEFAULT_MAX_STORED_JOBS, _max_stored_jobs

    assert _max_stored_jobs() == DEFAULT_MAX_STORED_JOBS
