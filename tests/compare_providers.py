#!/usr/bin/env python3
"""
Compare BCP Calculator Results Between Providers

This script processes a set of user stories with both OpenAI and Claude providers,
then generates a comparison report of the results across any supported BCP version.
"""

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import matplotlib
import pandas as pd
from dotenv import load_dotenv

matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from bcp import BCPCalculator, resolve_pipeline, setup_logger


def parse_arguments(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Compare BCP calculation results between providers."
    )
    parser.add_argument(
        "--stories-dir",
        type=str,
        default="tests/data",
        help="Directory containing user story files (default: tests/data)",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="tests/results",
        help="Directory to save results (default: tests/results)",
    )
    parser.add_argument(
        "--log-level",
        type=str,
        choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
        default="INFO",
        help="Set the logging level (default: INFO)",
    )
    parser.add_argument(
        "--format",
        type=str,
        choices=["json", "csv", "excel"],
        default="excel",
        help="Output format for comparison (default: excel)",
    )
    parser.add_argument(
        "--version",
        dest="version",
        type=str,
        default=None,
        help="Optional BCP pipeline version (13d, simplified-v2, simplified-v1, independent, fp-snap)",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Optional model name override for the selected providers",
    )
    return parser.parse_args(argv)


def process_story(
    story_path: str,
    provider: str,
    logger: logging.Logger,
    version: Optional[str] = None,
    model_name: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Process a single story with the specified provider.

    Args:
        story_path: Path to the story file
        provider: Provider name ('openai' or 'claude')
        logger: Logger instance
        version: Optional BCP pipeline version
        model_name: Optional model name override

    Returns:
        Dictionary with results
    """
    logger.info(f"Processing {os.path.basename(story_path)} with {provider}")

    try:
        with open(story_path, "r", encoding="utf-8") as file:
            story_content = file.read()

        calculator = BCPCalculator(
            logger,
            provider_name=provider,
            version=version,
            model_name=model_name,
        )

        start_time = time.time()
        results = calculator.calculate_bcp(story_content)
        end_time = time.time()

        results["processing_time"] = end_time - start_time
        results["provider"] = provider
        results["story_file"] = os.path.basename(story_path)

        logger.info(
            f"Completed {os.path.basename(story_path)} with {provider} "
            f"in {end_time - start_time:.2f} seconds"
        )
        return results

    except Exception as exc:
        logger.error(f"Error processing {os.path.basename(story_path)} with {provider}: {exc}")
        return {
            "story_name": os.path.basename(story_path),
            "error": str(exc),
            "provider": provider,
            "story_file": os.path.basename(story_path),
            "version": version or "",
            "model": model_name or "",
            "model_validated": False,
            "warnings": [],
            "breakdown": {},
            "total_bcp": 0,
            "processing_time": 0,
        }


def collect_breakdown_keys(results: List[Dict[str, Any]]) -> List[str]:
    """Collect unique breakdown keys across all result payloads preserving first-seen order."""
    breakdown_keys: List[str] = []
    for result in results:
        breakdown = result.get("breakdown", {})
        if isinstance(breakdown, dict):
            for key in breakdown.keys():
                if key not in breakdown_keys:
                    breakdown_keys.append(key)
    return breakdown_keys


def generate_comparison(
    results: List[Dict[str, Any]],
    output_dir: str,
    output_format: str,
    logger: logging.Logger,
) -> str:
    """
    Generate a comparison report from the results using dynamic breakdown columns.

    Args:
        results: List of result dictionaries
        output_dir: Directory to save output files
        output_format: Output format (json, csv, or excel)
        logger: Logger instance

    Returns:
        Path to the generated report file
    """
    os.makedirs(output_dir, exist_ok=True)
    breakdown_keys = collect_breakdown_keys(results)

    comparison_data: List[Dict[str, Any]] = []
    tabular_data: List[Dict[str, Any]] = []

    for result in results:
        raw_warnings = result.get("warnings", [])
        warnings_list = list(raw_warnings) if isinstance(raw_warnings, list) else []
        breakdown = result.get("breakdown", {})
        breakdown_dict = breakdown if isinstance(breakdown, dict) else {}

        base_row: Dict[str, Any] = {
            "Story": result.get("story_name", "Unknown"),
            "File": result.get("story_file", "unknown"),
            "Provider": result.get("provider", "unknown"),
            "version": result.get("version", ""),
            "model": result.get("model", ""),
            "model_validated": result.get("model_validated", True),
            "warnings": warnings_list,
            "Total BCP": result.get("total_bcp", 0),
        }
        for key in breakdown_keys:
            base_row[key] = breakdown_dict.get(key, 0)
        base_row["Processing Time (s)"] = result.get("processing_time", 0)

        comparison_data.append(base_row)

        tabular_row = dict(base_row)
        tabular_row["warnings"] = "; ".join(str(item) for item in warnings_list)
        tabular_data.append(tabular_row)

    df = pd.DataFrame(tabular_data)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    numeric_metrics = ["Total BCP", *breakdown_keys, "Processing Time (s)"]

    if output_format == "json":
        output_file = os.path.join(output_dir, f"comparison_results_{timestamp}.json")
        with open(output_file, "w", encoding="utf-8") as file:
            json.dump(comparison_data, file, indent=2, ensure_ascii=False)
    elif output_format == "csv":
        output_file = os.path.join(output_dir, f"comparison_results_{timestamp}.csv")
        df.to_csv(output_file, index=False)
    else:
        output_file = os.path.join(output_dir, f"comparison_results_{timestamp}.xlsx")
        pivot_df = df.pivot_table(
            index="File",
            columns="Provider",
            values=numeric_metrics,
            aggfunc="mean",
        )

        if "openai" in df["Provider"].values and "claude" in df["Provider"].values:
            diff_df = pd.DataFrame(index=pivot_df.index)
            for metric in numeric_metrics:
                if (metric, "openai") in pivot_df.columns and (
                    metric,
                    "claude",
                ) in pivot_df.columns:
                    openai_series = pivot_df[(metric, "openai")]
                    claude_series = pivot_df[(metric, "claude")]
                    diff_df[f"{metric} Diff"] = openai_series - claude_series
                    denominator = claude_series.replace(0, pd.NA)
                    diff_df[f"{metric} % Diff"] = ((openai_series / denominator) - 1) * 100

            with pd.ExcelWriter(output_file) as writer:
                df.to_excel(writer, sheet_name="Raw Data", index=False)
                pivot_df.to_excel(writer, sheet_name="Provider Comparison")
                diff_df.to_excel(writer, sheet_name="Differences")

            create_comparison_charts(df, output_dir, timestamp, breakdown_keys)
        else:
            df.to_excel(output_file, index=False)

    logger.info(f"Comparison report saved to {output_file}")
    return output_file


def create_comparison_charts(
    df: pd.DataFrame,
    output_dir: str,
    timestamp: str,
    breakdown_keys: Optional[List[str]] = None,
) -> None:
    """
    Create charts comparing provider results using dynamic breakdown columns.

    Args:
        df: DataFrame with comparison data
        output_dir: Directory to save charts
        timestamp: Timestamp for file naming
        breakdown_keys: Dynamic breakdown dimension column names
    """
    charts_dir = os.path.join(output_dir, "charts")
    os.makedirs(charts_dir, exist_ok=True)

    plt.figure(figsize=(12, 8))
    pivot_total = df.pivot(index="File", columns="Provider", values="Total BCP")
    pivot_total.plot(kind="bar")
    plt.title("Total BCP Comparison by Story")
    plt.xlabel("Story")
    plt.ylabel("Total BCP")
    plt.tight_layout()
    plt.savefig(os.path.join(charts_dir, f"total_bcp_comparison_{timestamp}.png"))
    plt.close("all")

    plt.figure(figsize=(12, 8))
    pivot_time = df.pivot(index="File", columns="Provider", values="Processing Time (s)")
    pivot_time.plot(kind="bar")
    plt.title("Processing Time Comparison by Story")
    plt.xlabel("Story")
    plt.ylabel("Time (seconds)")
    plt.tight_layout()
    plt.savefig(os.path.join(charts_dir, f"processing_time_comparison_{timestamp}.png"))
    plt.close("all")

    components = [key for key in (breakdown_keys or []) if key in df.columns]
    if components:
        provider_components = df.groupby("Provider")[components].mean()
        plt.figure(figsize=(10, 6))
        provider_components.plot(kind="bar")
        plt.title("Average Component Scores by Provider")
        plt.xlabel("Provider")
        plt.ylabel("Average Score")
        plt.tight_layout()
        plt.savefig(os.path.join(charts_dir, f"component_comparison_{timestamp}.png"))
        plt.close("all")


def main() -> None:
    """Main entry point for the comparison script."""
    load_dotenv()
    args = parse_arguments()

    log_level = getattr(logging, args.log_level)
    logger = setup_logger(log_level)

    try:
        resolve_pipeline(args.version)
    except ValueError as exc:
        logger.error(str(exc))
        sys.exit(1)

    os.makedirs(args.output_dir, exist_ok=True)

    story_dir = Path(args.stories_dir)
    story_files = sorted(story_dir.glob("*.md"))

    if not story_files:
        logger.error(f"No story files found in {args.stories_dir}")
        sys.exit(1)

    results: List[Dict[str, Any]] = []

    for story_file in story_files:
        openai_result = process_story(
            str(story_file),
            "openai",
            logger,
            version=args.version,
            model_name=args.model,
        )
        results.append(openai_result)

        claude_result = process_story(
            str(story_file),
            "claude",
            logger,
            version=args.version,
            model_name=args.model,
        )
        results.append(claude_result)

        story_name = os.path.splitext(story_file.name)[0]

        with open(
            os.path.join(args.output_dir, f"{story_name}_openai.json"),
            "w",
            encoding="utf-8",
        ) as file:
            json.dump(openai_result, file, indent=2, ensure_ascii=False)

        with open(
            os.path.join(args.output_dir, f"{story_name}_claude.json"),
            "w",
            encoding="utf-8",
        ) as file:
            json.dump(claude_result, file, indent=2, ensure_ascii=False)

    generate_comparison(results, args.output_dir, args.format, logger)
    logger.info("Comparison completed successfully")


if __name__ == "__main__":
    main()
