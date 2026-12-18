"""Unit tests for the multi-version BCPClient Python SDK."""

import json
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import MagicMock, patch

import pytest

from src.bcp import SUPPORTED_VERSIONS, list_pipelines
from src.sdk import BCPClient, __version__


def _sample_result(version: str = "13d", model_validated: bool = True) -> Dict[str, Any]:
    warnings = [] if model_validated else [f"Unvalidated model for {version}"]
    return {
        "story_name": "Sample Story",
        "version": version,
        "pipeline_id": f"pipeline-{version}",
        "model": "gpt-6-luna" if model_validated else "custom-model",
        "model_validated": model_validated,
        "warnings": warnings,
        "total_bcp": 18,
        "breakdown": {"business_rules": 10, "boundaries": 8},
        "maturity": {} if version == "fp-snap" else {"complexity": 4, "invest": 4},
        "cells": {},
    }


def test_sdk_package_exports() -> None:
    assert BCPClient is not None
    assert isinstance(__version__, str)


def test_client_init_forwards_version_model_and_max_workers() -> None:
    with patch("src.sdk.client.BCPCalculator") as mock_calc_cls:
        client = BCPClient(
            log_level="DEBUG",
            provider="claude",
            version="simplified-v2",
            model_name="mistral-small-2503",
            max_workers=8,
        )

    assert client.provider == "claude"
    assert client.version == "simplified-v2"
    assert client.model_name == "mistral-small-2503"
    assert client.max_workers == 8
    mock_calc_cls.assert_called_once_with(
        client.logger,
        provider_name="claude",
        max_workers=8,
        version="simplified-v2",
        model_name="mistral-small-2503",
    )


def test_client_init_fails_fast_on_invalid_version_before_calculator() -> None:
    with patch("src.sdk.client.BCPCalculator") as mock_calc_cls:
        with pytest.raises(ValueError, match="Unsupported BCP version"):
            BCPClient(version="nonexistent-version")
        mock_calc_cls.assert_not_called()


def test_calculate_propagates_version_and_governance_fields() -> None:
    mock_calc = MagicMock()
    mock_calc.calculate_bcp.return_value = _sample_result("fp-snap", model_validated=False)

    with patch("src.sdk.client.BCPCalculator", return_value=mock_calc):
        client = BCPClient(version="13d")
        result = client.calculate("Story text", version="fp-snap")

    mock_calc.calculate_bcp.assert_called_once_with("Story text", version="fp-snap")
    assert result["version"] == "fp-snap"
    assert result["model_validated"] is False
    assert result["warnings"] == ["Unvalidated model for fp-snap"]


def test_calculate_file_reads_story_and_raises_for_missing(tmp_path: Path) -> None:
    story_path = tmp_path / "story.md"
    story_path.write_text("# Story\nDetails", encoding="utf-8")

    mock_calc = MagicMock()
    mock_calc.calculate_bcp.return_value = _sample_result("simplified-v1")

    with patch("src.sdk.client.BCPCalculator", return_value=mock_calc):
        client = BCPClient()
        result = client.calculate_file(story_path, version="simplified-v1")

    assert result["version"] == "simplified-v1"
    mock_calc.calculate_bcp.assert_called_once_with("# Story\nDetails", version="simplified-v1")

    with patch("src.sdk.client.BCPCalculator", return_value=mock_calc):
        client = BCPClient()
        with pytest.raises(FileNotFoundError):
            client.calculate_file(tmp_path / "missing.md")


def test_batch_calculate_processes_directory_handles_errors_and_writes_output(
    tmp_path: Path,
) -> None:
    stories_dir = tmp_path / "stories"
    stories_dir.mkdir()
    (stories_dir / "a_good.md").write_text("Good story", encoding="utf-8")
    (stories_dir / "b_bad.md").write_text("Bad story", encoding="utf-8")
    output_file = tmp_path / "nested" / "batch_out.json"

    mock_calc = MagicMock()
    mock_calc.calculate_bcp.side_effect = [
        _sample_result("independent"),
        RuntimeError("LLM failure"),
    ]

    with patch("src.sdk.client.BCPCalculator", return_value=mock_calc):
        client = BCPClient()
        results = client.batch_calculate(
            stories_dir,
            output_path=output_file,
            file_pattern="*.md",
            version="independent",
        )

    assert "a_good.md" in results
    assert results["a_good.md"]["version"] == "independent"
    assert results["b_bad.md"] == {"error": "LLM failure"}
    assert output_file.exists()
    written = json.loads(output_file.read_text(encoding="utf-8"))
    assert written["a_good.md"]["total_bcp"] == 18
    assert written["b_bad.md"] == {"error": "LLM failure"}

    mock_calc.calculate_bcp.side_effect = [
        _sample_result("13d"),
        _sample_result("13d"),
    ]
    with patch("src.sdk.client.BCPCalculator", return_value=mock_calc):
        client = BCPClient()
        no_file_results = client.batch_calculate(stories_dir, output_path=None)
    assert len(no_file_results) == 2

    with patch("src.sdk.client.BCPCalculator", return_value=mock_calc):
        client = BCPClient()
        with pytest.raises(NotADirectoryError):
            client.batch_calculate(tmp_path / "not_a_dir")


def test_compare_providers_preserves_version_and_model_and_restores_in_finally() -> None:
    created_configs: List[Dict[str, Any]] = []

    def fake_calculator(*args: Any, **kwargs: Any) -> MagicMock:
        created_configs.append(dict(kwargs))
        calc = MagicMock()
        if kwargs["provider_name"] == "claude":
            calc.calculate_bcp.side_effect = RuntimeError("Claude unavailable")
        else:
            calc.calculate_bcp.return_value = _sample_result(
                version=kwargs["version"] or "13d",
                model_validated=False,
            )
        return calc

    with patch("src.sdk.client.BCPCalculator", side_effect=fake_calculator):
        client = BCPClient(
            provider="openai",
            version="simplified-v2",
            model_name="mistral-small-2503",
            max_workers=4,
        )
        results = client.compare_providers("Compare this story")

    assert results["openai"]["version"] == "simplified-v2"
    assert results["openai"]["model_validated"] is False
    assert results["claude"] == {"error": "Claude unavailable"}
    assert client.provider == "openai"

    assert len(created_configs) == 4
    assert created_configs[1]["provider_name"] == "openai"
    assert created_configs[1]["version"] == "simplified-v2"
    assert created_configs[1]["model_name"] == "mistral-small-2503"
    assert created_configs[2]["provider_name"] == "claude"
    assert created_configs[2]["version"] == "simplified-v2"
    assert created_configs[2]["model_name"] == "mistral-small-2503"
    assert created_configs[3]["provider_name"] == "openai"
    assert created_configs[3]["version"] == "simplified-v2"
    assert created_configs[3]["model_name"] == "mistral-small-2503"


def test_compare_providers_override_restores_original_client_settings() -> None:
    created_configs: List[Dict[str, Any]] = []

    def fake_calculator(*args: Any, **kwargs: Any) -> MagicMock:
        created_configs.append(dict(kwargs))
        calc = MagicMock()
        calc.calculate_bcp.return_value = _sample_result(version=kwargs["version"] or "13d")
        return calc

    with patch("src.sdk.client.BCPCalculator", side_effect=fake_calculator):
        client = BCPClient(provider="openai", version="13d", model_name="gpt-6-luna")
        results = client.compare_providers(
            "Story",
            providers=["bedrock"],
            version="fp-snap",
            model_name="gpt-4o-mini",
        )

    assert "bedrock" in results
    assert created_configs[1]["provider_name"] == "bedrock"
    assert created_configs[1]["version"] == "fp-snap"
    assert created_configs[1]["model_name"] == "gpt-4o-mini"
    assert created_configs[2]["provider_name"] == "openai"
    assert created_configs[2]["version"] == "13d"
    assert created_configs[2]["model_name"] == "gpt-6-luna"


def test_compare_versions_defaults_to_all_supported_versions() -> None:
    mock_calc = MagicMock()
    mock_calc.calculate_bcp.side_effect = lambda story, version=None: _sample_result(
        version=version or "13d",
        model_validated=(version == "13d"),
    )

    with patch("src.sdk.client.BCPCalculator", return_value=mock_calc):
        client = BCPClient()
        results = client.compare_versions("Story content")

    assert list(results.keys()) == list(SUPPORTED_VERSIONS)
    assert mock_calc.calculate_bcp.call_count == len(SUPPORTED_VERSIONS)
    assert results["13d"]["model_validated"] is True
    assert results["fp-snap"]["model_validated"] is False
    assert results["fp-snap"]["warnings"] == ["Unvalidated model for fp-snap"]


def test_compare_versions_resolves_aliases_and_validates_all_upfront_before_llm() -> None:
    mock_calc = MagicMock()
    mock_calc.calculate_bcp.side_effect = lambda story, version=None: _sample_result(
        version=version or "13d"
    )

    with patch("src.sdk.client.BCPCalculator", return_value=mock_calc):
        client = BCPClient()
        with pytest.raises(ValueError, match="Unsupported BCP version"):
            client.compare_versions("Story content", versions=["13d", "invalid-v99"])
        mock_calc.calculate_bcp.assert_not_called()

        alias_results = client.compare_versions("Story content", versions=["snap", "simplified"])

    assert list(alias_results.keys()) == ["fp-snap", "simplified-v1"]
    assert mock_calc.calculate_bcp.call_count == 2


def test_list_versions_delegates_to_list_pipelines() -> None:
    assert BCPClient.list_versions() == list_pipelines()
    assert len(BCPClient.list_versions()) == 5
