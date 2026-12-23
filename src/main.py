#!/usr/bin/env python3
"""
BCP Calculator - Command Line Interface

This script provides a CLI for calculating Business Complexity Points (BCP)
of user stories across all supported BCP pipeline versions and LLM providers.
"""

import argparse
import json
import logging
import os
import sys
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

from .bcp import DEFAULT_VERSION, BCPCalculator, list_pipelines, resolve_pipeline, setup_logger

SUPPORT_OUTPUT_KEYS = ("logicalRules", "interfaceElements", "integrations", "isFunctional")


def parse_arguments(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Calculate Business Complexity Points (BCP) for a user story."
    )
    parser.add_argument(
        "story_file",
        nargs="?",
        default=None,
        type=str,
        help="Path to the user story markdown file",
    )
    parser.add_argument(
        "--log-level",
        type=str,
        choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
        default="INFO",
        help="Set the logging level (default: INFO)",
    )
    parser.add_argument(
        "--output-file",
        type=str,
        default=None,
        help="Path to save the output results (default: print to stdout)",
    )
    parser.add_argument(
        "--format",
        type=str,
        choices=["text", "json"],
        default="json",
        help="Output format (default: json)",
    )
    parser.add_argument(
        "--provider",
        type=str,
        choices=["openai", "claude", "flow-openai", "bedrock", "openrouter", "huggingface"],
        default="openai",
        help="LLM provider to use (default: openai)",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=5,
        help="Maximum parallel threads per wave (default: 5)",
    )
    parser.add_argument(
        "--version",
        dest="version",
        type=str,
        default=None,
        help=(
            "BCP pipeline version (13d, simplified-v2, simplified-v1, independent, fp-snap); "
            "defaults to BCP_VERSION env var or '13d'"
        ),
    )
    parser.add_argument(
        "--list-versions",
        action="store_true",
        default=False,
        help="List supported BCP versions with their default and validated models and exit",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Optional model name override for the selected provider",
    )
    return parser.parse_args(argv)


def format_versions_list() -> str:
    """Format all supported BCP pipeline versions with model governance details."""
    lines: List[str] = ["=== SUPPORTED BCP VERSIONS ===", ""]
    for item in list_pipelines():
        version = str(item["version"])
        label = f"{version} (default)" if version == DEFAULT_VERSION else version
        validated = item.get("validated_models", [])
        if validated:
            models_summary = ", ".join(str(model) for model in validated)
        else:
            models_summary = f"calibrated reference model ({item['default_model']})"
        aliases = ", ".join(str(alias) for alias in item.get("aliases", []))

        lines.append(f"- {label}: {item['name']}")
        lines.append(f"  Pipeline ID: {item['pipeline_id']}")
        lines.append(f"  Cells: {item['cell_count']} | Maturity: {item['has_maturity']}")
        lines.append(f"  Default model: {item['default_model']}")
        lines.append(f"  Validated models: {models_summary}")
        lines.append(f"  Aliases: {aliases}")
        lines.append(f"  Description: {item['description']}")
        lines.append("")
    return "\n".join(lines)


def read_story_file(file_path: str, logger: logging.Logger) -> str:
    """Read content from a story file."""
    if not os.path.isfile(file_path):
        logger.error(f"Story file not found: {file_path}")
        sys.exit(1)

    try:
        with open(file_path, "r", encoding="utf-8") as file:
            return file.read()
    except Exception as exc:
        logger.error(f"Error reading story file: {exc}")
        sys.exit(1)


def calculate_bcp_for_story(
    story_content: str,
    provider: str,
    logger: logging.Logger,
    max_workers: int = 5,
    version: Optional[str] = None,
    model_name: Optional[str] = None,
) -> Dict[str, Any]:
    """Calculate BCP for a given story."""
    try:
        calculator = BCPCalculator(
            logger,
            provider_name=provider,
            max_workers=max_workers,
            version=version,
            model_name=model_name,
        )
        return calculator.calculate_bcp(story_content)
    except Exception as exc:
        logger.error(f"Error calculating BCP: {exc}")
        sys.exit(1)


def save_or_print_results(
    results: Dict[str, Any],
    output_format: str,
    output_file: Optional[str] = None,
    logger: Optional[logging.Logger] = None,
) -> None:
    """Save results to file or print to stdout."""
    formatted_results = (
        format_results_json(results) if output_format == "json" else format_results_text(results)
    )

    if output_file:
        try:
            with open(output_file, "w", encoding="utf-8") as file:
                file.write(formatted_results)
            if logger:
                logger.info(f"Results saved to {output_file}")
        except Exception as exc:
            if logger:
                logger.error(f"Error saving results to {output_file}: {exc}")
            sys.exit(1)
    else:
        print(formatted_results)


def main() -> None:
    """Main entry point for the BCP Calculator CLI."""
    load_dotenv()
    args = parse_arguments()

    log_level = getattr(logging, args.log_level)
    logger = setup_logger(log_level)

    if args.list_versions:
        print(format_versions_list())
        return

    if not args.story_file:
        logger.error("story_file is required unless --list-versions is specified")
        sys.exit(2)

    try:
        resolve_pipeline(args.version)
    except ValueError as exc:
        logger.error(str(exc))
        sys.exit(1)

    story_content = read_story_file(args.story_file, logger)
    results = calculate_bcp_for_story(
        story_content,
        args.provider,
        logger,
        max_workers=args.max_workers,
        version=args.version,
        model_name=args.model,
    )
    save_or_print_results(results, args.format, args.output_file, logger)


def format_results_json(results: Dict[str, Any]) -> str:
    """Format the pipeline calculation results as JSON."""
    formatted_cells: Dict[str, Dict[str, Any]] = {}
    cells = results.get("cells", {})
    for cell_name, cell_result in cells.items():
        if isinstance(cell_result, dict):
            raw = cell_result.get("raw_output", {})
            raw_dict = raw if isinstance(raw, dict) else {}
            cell_entry: Dict[str, Any] = {
                "score": cell_result.get("score", 0),
                "summary": raw_dict.get("summary", ""),
                "classification": raw_dict.get("classification", ""),
            }
            if "error" in raw_dict:
                cell_entry["error"] = raw_dict["error"]
            for key, value in raw_dict.items():
                if key.startswith("dimension_"):
                    cell_entry[key] = value
            for support_key in SUPPORT_OUTPUT_KEYS:
                if support_key in raw_dict:
                    cell_entry[support_key] = raw_dict[support_key]
            formatted_cells[cell_name] = cell_entry
        else:
            formatted_cells[cell_name] = {"raw_response": str(cell_result)}

    json_output: Dict[str, Any] = {
        "story_name": results.get("story_name", "Unknown"),
        "version": results.get("version", DEFAULT_VERSION),
        "pipeline_id": results.get("pipeline_id", "bcp-calculator-13dimensions-v2"),
        "model": results.get("model", ""),
        "model_validated": results.get("model_validated", True),
        "warnings": results.get("warnings", []),
        "total_bcp": results.get("total_bcp", 0),
        "breakdown": results.get("breakdown", {}),
        "maturity": results.get("maturity", {}),
        "cells": formatted_cells,
    }

    return json.dumps(json_output, indent=2, ensure_ascii=False)


def format_results_text(results: Dict[str, Any]) -> str:
    """Format the pipeline calculation results as human-readable text."""
    output: List[str] = []
    version = str(results.get("version") or DEFAULT_VERSION)

    if version == DEFAULT_VERSION:
        output.append("=== BCP 13 DIMENSIONS — RESULTS ===")
    else:
        output.append(f"=== BCP {version.upper()} — RESULTS ===")

    output.append(f"Story: {results.get('story_name', 'Unknown')}")
    output.append(f"Version: {version}")
    model = results.get("model")
    if model:
        validation_label = "validated" if results.get("model_validated", True) else "UNVALIDATED"
        output.append(f"Model: {model} ({validation_label})")
    output.append("")

    warnings = results.get("warnings") or []
    if warnings:
        output.append("=== WARNINGS ===")
        for warning in warnings:
            output.append(f"  - {warning}")
        output.append("")

    output.append("=== DIMENSION BREAKDOWN ===")
    breakdown = results.get("breakdown", {})
    for dim, score in breakdown.items():
        output.append(f"  {dim}: {score}")
    output.append("")

    maturity = results.get("maturity") or {}
    if maturity:
        output.append("=== MATURITY ===")
        output.append(f"  Complexity Maturity: {maturity.get('complexity', 'N/A')}")
        output.append(f"  INVEST Maturity: {maturity.get('invest', 'N/A')}")
        output.append("")

    output.append("=== CELL DETAILS ===")
    cells = results.get("cells", {})
    for cell_name, cell_result in cells.items():
        score = cell_result.get("score", "N/A") if isinstance(cell_result, dict) else "N/A"
        output.append(f"  {cell_name}: score={score}")
    output.append("")

    output.append("=== TOTAL BCP ===")
    output.append(f"  Total: {results.get('total_bcp', 0)}")
    output.append("")

    return "\n".join(output)


if __name__ == "__main__":
    main()
