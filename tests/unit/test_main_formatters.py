"""Unit tests for CLI argument parsing, formatters, and entry point in src/main.py."""

import json
import logging
from pathlib import Path
from typing import Any, Dict
from unittest.mock import MagicMock, patch

import pytest

from src.main import (
    calculate_bcp_for_story,
    format_results_json,
    format_results_text,
    format_versions_list,
    main,
    parse_arguments,
    read_story_file,
    save_or_print_results,
)


def test_format_results_json_structure() -> None:
    results = {
        "story_name": "Story",
        "total_bcp": 45,
        "breakdown": {"business_rules": 8, "interface_elements": 11, "nfr": 3},
        "maturity": {"complexity": 3, "invest": 4},
        "cells": {
            "functional_business_rules": {"score": 8, "raw_output": {"summary": "2 rules"}},
            "complexity_maturity": {
                "score": 3,
                "raw_output": {"classification": "Meets Basic Standards"},
            },
        },
    }
    out = format_results_json(results)
    assert '"total_bcp": 45' in out
    assert '"breakdown"' in out
    assert '"maturity"' in out
    assert '"cells"' in out


def test_format_results_text_contains_sections() -> None:
    results = {
        "story_name": "Test Story",
        "total_bcp": 42,
        "breakdown": {"business_rules": 8, "nfr": 3},
        "maturity": {"complexity": 3, "invest": 4},
        "cells": {
            "functional_business_rules": {"score": 8, "raw_output": {}},
        },
    }
    out = format_results_text(results)
    assert "=== TOTAL BCP ===" in out
    assert "Total: 42" in out
    assert "=== DIMENSION BREAKDOWN ===" in out
    assert "=== MATURITY ===" in out


def test_parse_arguments_defaults_and_optional_story_file() -> None:
    args = parse_arguments([])
    assert args.story_file is None
    assert args.version is None
    assert args.model is None
    assert args.list_versions is False
    assert args.format == "json"
    assert args.provider == "openai"
    assert args.max_workers == 5


def test_parse_arguments_with_version_model_and_list_versions() -> None:
    args = parse_arguments(
        [
            "story.md",
            "--version",
            "simplified-v2",
            "--model",
            "mistral-small-2503",
            "--format",
            "text",
            "--provider",
            "claude",
            "--max-workers",
            "3",
        ]
    )
    assert args.story_file == "story.md"
    assert args.version == "simplified-v2"
    assert args.model == "mistral-small-2503"
    assert args.format == "text"
    assert args.provider == "claude"
    assert args.max_workers == 3

    list_args = parse_arguments(["--list-versions"])
    assert list_args.list_versions is True
    assert list_args.story_file is None


def test_format_versions_list_displays_all_five_versions_and_models() -> None:
    output = format_versions_list()
    assert "13d (default)" in output
    assert "bcp-calculator-13dimensions-v2" in output
    assert "gpt-6-luna" in output
    assert "gemini-3.5-flash-lite" in output
    assert "gemini-3.1-flash-lite" in output
    assert "amazon.nova-lite" in output

    assert "simplified-v2" in output
    assert "calibrated reference model (mistral-small-2503)" in output

    assert "simplified-v1" in output
    assert "independent" in output
    assert "fp-snap" in output
    assert "calibrated reference model (gpt-4o-mini)" in output
    assert "Maturity: False" in output

    positions = [
        output.index("- 13d (default)"),
        output.index("- simplified-v2:"),
        output.index("- simplified-v1:"),
        output.index("- independent:"),
        output.index("- fp-snap:"),
    ]
    assert positions == sorted(positions)


def test_format_results_json_preserves_governance_support_ifpug_and_errors() -> None:
    results: Dict[str, Any] = {
        "story_name": "Checkout Story",
        "version": "fp-snap",
        "pipeline_id": "bcp-calculator-snap-v1",
        "model": "gpt-5-unvalidated",
        "model_validated": False,
        "warnings": ["Model 'gpt-5-unvalidated' is not validated for fp-snap."],
        "total_bcp": 25,
        "breakdown": {"fp_scoring": 15, "snap_scoring": 10},
        "maturity": {},
        "cells": {
            "fp_scoring": {
                "score": 15,
                "raw_output": {
                    "summary": "IFPUG summary",
                    "dimension_ilf": 7,
                    "dimension_ei": 8,
                },
            },
            "break_elements": {
                "score": 0,
                "raw_output": {
                    "logicalRules": ["Rule A"],
                    "interfaceElements": ["Button B"],
                    "integrations": ["API C"],
                    "isFunctional": True,
                },
            },
            "failed_cell": {
                "score": 0,
                "raw_output": {"error": "Upstream timeout"},
            },
            "non_dict_raw": {
                "score": 2,
                "raw_output": "raw string",
            },
            "non_dict_cell": "plain text response",
        },
    }

    parsed = json.loads(format_results_json(results))
    assert parsed["version"] == "fp-snap"
    assert parsed["pipeline_id"] == "bcp-calculator-snap-v1"
    assert parsed["model"] == "gpt-5-unvalidated"
    assert parsed["model_validated"] is False
    assert parsed["warnings"] == ["Model 'gpt-5-unvalidated' is not validated for fp-snap."]
    assert parsed["cells"]["fp_scoring"]["dimension_ilf"] == 7
    assert parsed["cells"]["fp_scoring"]["dimension_ei"] == 8
    assert parsed["cells"]["break_elements"]["logicalRules"] == ["Rule A"]
    assert parsed["cells"]["break_elements"]["interfaceElements"] == ["Button B"]
    assert parsed["cells"]["break_elements"]["integrations"] == ["API C"]
    assert parsed["cells"]["break_elements"]["isFunctional"] is True
    assert parsed["cells"]["failed_cell"]["error"] == "Upstream timeout"
    assert parsed["cells"]["non_dict_raw"]["summary"] == ""
    assert parsed["cells"]["non_dict_cell"] == {"raw_response": "plain text response"}


def test_format_results_text_warnings_and_no_maturity_for_fp_snap() -> None:
    results: Dict[str, Any] = {
        "story_name": "SNAP Story",
        "version": "fp-snap",
        "model": "custom-model",
        "model_validated": False,
        "warnings": ["Unvalidated model used.", "Non-zero temperature."],
        "total_bcp": 19,
        "breakdown": {"fp_scoring": 11, "snap_scoring": 8},
        "maturity": {},
        "cells": {
            "fp_scoring": {"score": 11, "raw_output": {}},
            "snap_scoring": "unexpected",
        },
    }

    text = format_results_text(results)
    assert "=== BCP FP-SNAP — RESULTS ===" in text
    assert "Version: fp-snap" in text
    assert "Model: custom-model (UNVALIDATED)" in text
    assert "=== WARNINGS ===" in text
    assert "  - Unvalidated model used." in text
    assert "  - Non-zero temperature." in text
    assert "=== MATURITY ===" not in text
    assert "  snap_scoring: score=N/A" in text


def test_format_results_text_validated_model_omits_warnings_section() -> None:
    results: Dict[str, Any] = {
        "story_name": "Validated Story",
        "version": "13d",
        "model": "gpt-6-luna",
        "model_validated": True,
        "warnings": [],
        "total_bcp": 30,
        "breakdown": {"business_rules": 10},
        "maturity": {"complexity": 4, "invest": 5},
        "cells": {"functional_business_rules": {"score": 10, "raw_output": {}}},
    }

    text = format_results_text(results)
    assert "=== BCP 13 DIMENSIONS — RESULTS ===" in text
    assert "Model: gpt-6-luna (validated)" in text
    assert "=== WARNINGS ===" not in text
    assert "=== MATURITY ===" in text


def test_read_story_file_success_missing_and_io_error(tmp_path: Path) -> None:
    logger = logging.getLogger("test_read_story_file")
    story_path = tmp_path / "story.md"
    story_path.write_text("# Story\nAs a user...", encoding="utf-8")

    assert read_story_file(str(story_path), logger) == "# Story\nAs a user..."

    with pytest.raises(SystemExit) as missing_exc:
        read_story_file(str(tmp_path / "does_not_exist.md"), logger)
    assert missing_exc.value.code == 1

    with patch("builtins.open", side_effect=OSError("disk error")):
        with pytest.raises(SystemExit) as io_exc:
            read_story_file(str(story_path), logger)
        assert io_exc.value.code == 1


def test_calculate_bcp_for_story_forwards_version_and_model_and_handles_error() -> None:
    logger = logging.getLogger("test_calculate_bcp")
    mock_calc = MagicMock()
    mock_calc.calculate_bcp.return_value = {"total_bcp": 12, "version": "simplified-v2"}

    with patch("src.main.BCPCalculator", return_value=mock_calc) as mock_cls:
        res = calculate_bcp_for_story(
            "Story content",
            "openai",
            logger,
            max_workers=3,
            version="simplified-v2",
            model_name="mistral-small-2503",
        )
        assert res["total_bcp"] == 12
        mock_cls.assert_called_once_with(
            logger,
            provider_name="openai",
            max_workers=3,
            version="simplified-v2",
            model_name="mistral-small-2503",
        )
        mock_calc.calculate_bcp.assert_called_once_with("Story content")

    with patch("src.main.BCPCalculator", side_effect=RuntimeError("boom")):
        with pytest.raises(SystemExit) as exc:
            calculate_bcp_for_story("Story content", "openai", logger)
        assert exc.value.code == 1


def test_save_or_print_results_stdout_file_and_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    logger = logging.getLogger("test_save_or_print")
    sample = {
        "story_name": "Save Test",
        "version": "13d",
        "total_bcp": 10,
        "breakdown": {"business_rules": 10},
        "maturity": {"complexity": 3, "invest": 4},
        "cells": {},
    }

    save_or_print_results(sample, "json")
    captured_json = capsys.readouterr().out
    assert '"total_bcp": 10' in captured_json

    out_file = tmp_path / "result.txt"
    save_or_print_results(sample, "text", str(out_file), logger)
    assert "Total: 10" in out_file.read_text(encoding="utf-8")

    out_file_no_logger = tmp_path / "result_no_logger.json"
    save_or_print_results(sample, "json", str(out_file_no_logger), None)
    assert '"story_name": "Save Test"' in out_file_no_logger.read_text(encoding="utf-8")

    with patch("builtins.open", side_effect=OSError("write failed")):
        with pytest.raises(SystemExit) as exc_with_logger:
            save_or_print_results(sample, "json", str(out_file), logger)
        assert exc_with_logger.value.code == 1

        with pytest.raises(SystemExit) as exc_without_logger:
            save_or_print_results(sample, "json", str(out_file), None)
        assert exc_without_logger.value.code == 1


def test_main_list_versions_exits_cleanly_without_story_file(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with patch("sys.argv", ["bcp-calc", "--list-versions"]):
        with patch("src.main.BCPCalculator") as mock_calc:
            main()
            mock_calc.assert_not_called()

    out = capsys.readouterr().out
    assert "13d (default)" in out
    assert "fp-snap" in out


def test_main_missing_story_file_exits_code_2() -> None:
    with patch("sys.argv", ["bcp-calc"]):
        with pytest.raises(SystemExit) as exc:
            main()
        assert exc.value.code == 2


def test_main_invalid_version_fails_fast_before_reading_file_or_creating_provider() -> None:
    with patch("sys.argv", ["bcp-calc", "nonexistent.md", "--version", "unknown-v99"]):
        with patch("src.main.read_story_file") as mock_read:
            with patch("src.main.BCPCalculator") as mock_calc:
                with pytest.raises(SystemExit) as exc:
                    main()
                assert exc.value.code == 1
                mock_read.assert_not_called()
                mock_calc.assert_not_called()


def test_main_executes_pipeline_with_version_and_model(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    story_file = tmp_path / "story.md"
    story_file.write_text("As a user, I want to export reports.", encoding="utf-8")

    mock_calc = MagicMock()
    mock_calc.calculate_bcp.return_value = {
        "story_name": "Export reports",
        "version": "simplified-v2",
        "pipeline_id": "bcp-calculator-simplified-v2",
        "model": "mistral-small-2503",
        "model_validated": True,
        "warnings": [],
        "total_bcp": 14,
        "breakdown": {"business_rules": 5, "interface_elements": 4, "boundaries": 5},
        "maturity": {"complexity": 4, "invest": 4},
        "cells": {},
    }

    argv = [
        "bcp-calc",
        str(story_file),
        "--version",
        "simplified-v2",
        "--model",
        "mistral-small-2503",
        "--format",
        "text",
    ]
    with patch("sys.argv", argv):
        with patch("src.main.BCPCalculator", return_value=mock_calc) as mock_cls:
            main()

    mock_cls.assert_called_once()
    call_kwargs = mock_cls.call_args.kwargs
    assert call_kwargs["version"] == "simplified-v2"
    assert call_kwargs["model_name"] == "mistral-small-2503"
    out = capsys.readouterr().out
    assert "=== BCP SIMPLIFIED-V2 — RESULTS ===" in out
    assert "Model: mistral-small-2503 (validated)" in out
    assert "Total: 14" in out
