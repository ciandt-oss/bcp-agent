"""Unit tests for run_comparison.py and tests/compare_providers.py."""

import csv
import json
import logging
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

import run_comparison
from tests import compare_providers


def _make_result(
    provider: str,
    version: str,
    breakdown: Dict[str, Any],
    total_bcp: int,
    model: str = "gpt-6-luna",
    model_validated: bool = True,
    warnings: List[str] | None = None,
    story_file: str = "story1.md",
) -> Dict[str, Any]:
    return {
        "story_name": "Test Story",
        "story_file": story_file,
        "provider": provider,
        "version": version,
        "model": model,
        "model_validated": model_validated,
        "warnings": warnings if warnings is not None else [],
        "total_bcp": total_bcp,
        "breakdown": breakdown,
        "processing_time": 1.25,
    }


def test_run_comparison_builds_command_propagating_optional_flags() -> None:
    default_args = run_comparison.parse_arguments([])
    default_cmd = run_comparison.build_comparison_command(default_args)
    assert not any(arg.startswith("--version=") for arg in default_cmd)
    assert not any(arg.startswith("--model=") for arg in default_cmd)

    custom_args = run_comparison.parse_arguments(
        [
            "--stories-dir",
            "stories",
            "--output-dir",
            "out",
            "--format",
            "json",
            "--version",
            "simplified-v2",
            "--model",
            "mistral-small-2503",
        ]
    )
    custom_cmd = run_comparison.build_comparison_command(custom_args)
    assert "--version=simplified-v2" in custom_cmd
    assert "--model=mistral-small-2503" in custom_cmd
    assert "--format=json" in custom_cmd


def test_run_comparison_main_executes_and_validates_stories_dir(tmp_path: Path) -> None:
    missing_dir = tmp_path / "missing"
    with patch("sys.argv", ["run_comparison.py", "--stories-dir", str(missing_dir)]):
        with pytest.raises(SystemExit) as exc:
            run_comparison.main()
        assert exc.value.code == 1

    stories_dir = tmp_path / "stories"
    stories_dir.mkdir()
    out_dir = tmp_path / "results"
    argv = [
        "run_comparison.py",
        "--stories-dir",
        str(stories_dir),
        "--output-dir",
        str(out_dir),
        "--version",
        "fp-snap",
        "--model",
        "gpt-4o-mini",
    ]
    with patch("sys.argv", argv):
        with patch("os.execvp") as mock_execvp:
            run_comparison.main()
            mock_execvp.assert_called_once()
            passed_cmd = mock_execvp.call_args.args[1]
            assert "--version=fp-snap" in passed_cmd
            assert "--model=gpt-4o-mini" in passed_cmd


def test_compare_providers_parse_arguments_version_and_model() -> None:
    args = compare_providers.parse_arguments(
        ["--version", "fp-snap", "--model", "gpt-4o-mini", "--format", "csv"]
    )
    assert args.version == "fp-snap"
    assert args.model == "gpt-4o-mini"
    assert args.format == "csv"


def test_process_story_forwards_version_and_model_and_handles_errors(tmp_path: Path) -> None:
    story_path = tmp_path / "story1.md"
    story_path.write_text("# Story\nAs a user...", encoding="utf-8")
    logger = logging.getLogger("test_process_story")

    mock_calc = MagicMock()
    mock_calc.calculate_bcp.return_value = {
        "story_name": "Story 1",
        "version": "simplified-v2",
        "model": "mistral-small-2503",
        "model_validated": True,
        "warnings": [],
        "breakdown": {"business_rules": 5, "interface_elements": 3, "boundaries": 2},
        "total_bcp": 10,
    }

    with patch.object(compare_providers, "BCPCalculator", return_value=mock_calc) as mock_cls:
        res = compare_providers.process_story(
            str(story_path),
            "openai",
            logger,
            version="simplified-v2",
            model_name="mistral-small-2503",
        )

    mock_cls.assert_called_once_with(
        logger,
        provider_name="openai",
        version="simplified-v2",
        model_name="mistral-small-2503",
    )
    assert res["provider"] == "openai"
    assert res["story_file"] == "story1.md"
    assert res["version"] == "simplified-v2"

    with patch.object(compare_providers, "BCPCalculator", side_effect=RuntimeError("api fail")):
        err_res = compare_providers.process_story(
            str(story_path),
            "claude",
            logger,
            version="simplified-v2",
            model_name="claude-test",
        )
    assert err_res["error"] == "api fail"
    assert err_res["model_validated"] is False
    assert err_res["warnings"] == []


@pytest.mark.parametrize(
    ("version", "breakdown"),
    [
        ("simplified-v2", {"business_rules": 8, "interface_elements": 6, "boundaries": 4}),
        ("fp-snap", {"fp_scoring": 15, "snap_scoring": 12}),
        (
            "13d",
            {
                "business_rules": 8,
                "interface_elements": 6,
                "solution_variabilities": 2,
                "domain_entities": 3,
                "new_domain_entities": 2,
                "roles_permissions": 1,
                "boundaries": 4,
                "background_processes": 0,
                "notifications": 1,
                "audits": 1,
                "nfr": 5,
            },
        ),
    ],
)
def test_generate_comparison_json_and_csv_use_dynamic_breakdown_and_preserve_governance(
    tmp_path: Path,
    version: str,
    breakdown: Dict[str, Any],
) -> None:
    logger = logging.getLogger("test_generate_comparison")
    total = sum(breakdown.values())
    results = [
        _make_result(
            provider="openai",
            version=version,
            breakdown=breakdown,
            total_bcp=total,
            model="unvalidated-model",
            model_validated=False,
            warnings=["Unvalidated model warning"],
        ),
        _make_result(
            provider="claude",
            version=version,
            breakdown=breakdown,
            total_bcp=total,
            model="claude-model",
            model_validated=True,
            warnings=[],
        ),
    ]

    json_file = compare_providers.generate_comparison(results, str(tmp_path), "json", logger)
    payload = json.loads(Path(json_file).read_text(encoding="utf-8"))
    assert len(payload) == 2
    assert payload[0]["version"] == version
    assert payload[0]["model"] == "unvalidated-model"
    assert payload[0]["model_validated"] is False
    assert payload[0]["warnings"] == ["Unvalidated model warning"]
    for key, expected_value in breakdown.items():
        assert payload[0][key] == expected_value
    assert "Business Rules" not in payload[0]
    assert "UI Elements" not in payload[0]
    assert "External Integrations" not in payload[0]

    csv_file = compare_providers.generate_comparison(results, str(tmp_path), "csv", logger)
    with open(csv_file, "r", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        fieldnames = reader.fieldnames or []
        rows = list(reader)

    for key in breakdown:
        assert key in fieldnames
    assert "version" in fieldnames
    assert "model" in fieldnames
    assert "model_validated" in fieldnames
    assert "warnings" in fieldnames
    assert rows[0]["warnings"] == "Unvalidated model warning"


def test_generate_comparison_excel_and_charts_with_dynamic_columns(tmp_path: Path) -> None:
    logger = logging.getLogger("test_excel_comparison")
    results = [
        _make_result(
            provider="openai",
            version="fp-snap",
            breakdown={"fp_scoring": 14, "snap_scoring": 10},
            total_bcp=24,
            model="gpt-4o-mini",
            model_validated=True,
        ),
        _make_result(
            provider="claude",
            version="fp-snap",
            breakdown={"fp_scoring": 12, "snap_scoring": 0},
            total_bcp=12,
            model="claude-3-5-haiku",
            model_validated=False,
            warnings=["Unvalidated model"],
        ),
    ]

    excel_file = compare_providers.generate_comparison(results, str(tmp_path), "excel", logger)
    assert Path(excel_file).exists()

    raw_df = pd.read_excel(excel_file, sheet_name="Raw Data")
    assert "fp_scoring" in raw_df.columns
    assert "snap_scoring" in raw_df.columns
    assert "model_validated" in raw_df.columns
    assert "warnings" in raw_df.columns

    diff_df = pd.read_excel(excel_file, sheet_name="Differences")
    assert "fp_scoring Diff" in diff_df.columns
    assert "snap_scoring Diff" in diff_df.columns

    charts_dir = tmp_path / "charts"
    assert list(charts_dir.glob("total_bcp_comparison_*.png"))
    assert list(charts_dir.glob("processing_time_comparison_*.png"))
    assert list(charts_dir.glob("component_comparison_*.png"))

    single_provider_dir = tmp_path / "single"
    single_excel = compare_providers.generate_comparison(
        [results[0]], str(single_provider_dir), "excel", logger
    )
    assert Path(single_excel).exists()


def test_compare_providers_main_invalid_version_and_happy_path(tmp_path: Path) -> None:
    with patch("sys.argv", ["compare_providers.py", "--version", "bad-v99"]):
        with pytest.raises(SystemExit) as exc:
            compare_providers.main()
        assert exc.value.code == 1

    stories_dir = tmp_path / "stories"
    stories_dir.mkdir()
    (stories_dir / "story1.md").write_text("# Story 1", encoding="utf-8")
    out_dir = tmp_path / "out"

    mock_calc = MagicMock()
    mock_calc.calculate_bcp.return_value = {
        "story_name": "Story 1",
        "version": "fp-snap",
        "model": "gpt-4o-mini",
        "model_validated": True,
        "warnings": [],
        "breakdown": {"fp_scoring": 10, "snap_scoring": 5},
        "total_bcp": 15,
    }

    argv = [
        "compare_providers.py",
        "--stories-dir",
        str(stories_dir),
        "--output-dir",
        str(out_dir),
        "--format",
        "json",
        "--version",
        "fp-snap",
        "--model",
        "gpt-4o-mini",
    ]
    with patch("sys.argv", argv):
        with patch.object(compare_providers, "BCPCalculator", return_value=mock_calc) as mock_cls:
            compare_providers.main()

    assert mock_cls.call_count == 2
    for call in mock_cls.call_args_list:
        assert call.kwargs["version"] == "fp-snap"
        assert call.kwargs["model_name"] == "gpt-4o-mini"
    assert (out_dir / "story1_openai.json").exists()
    assert (out_dir / "story1_claude.json").exists()
    assert list(out_dir.glob("comparison_results_*.json"))
