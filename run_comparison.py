#!/usr/bin/env python3
"""
Run Provider Comparison

This script is a convenient wrapper to run the provider comparison tool.
"""

import argparse
import os
import sys
from pathlib import Path
from typing import List, Optional


def parse_arguments(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description="Run BCP provider comparison on test stories.")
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


def build_comparison_command(args: argparse.Namespace) -> List[str]:
    """Build the command argument list for invoking the provider comparison script."""
    command = [
        sys.executable,
        os.path.join("tests", "compare_providers.py"),
        f"--stories-dir={args.stories_dir}",
        f"--output-dir={args.output_dir}",
        f"--log-level={args.log_level}",
        f"--format={args.format}",
    ]
    if args.version:
        command.append(f"--version={args.version}")
    if args.model:
        command.append(f"--model={args.model}")
    return command


def main() -> None:
    """Main entry point for the wrapper script."""
    args = parse_arguments()

    stories_dir = Path(args.stories_dir)
    output_dir = Path(args.output_dir)

    if not stories_dir.exists():
        print(f"Error: Stories directory '{stories_dir}' does not exist.")
        sys.exit(1)

    output_dir.mkdir(exist_ok=True, parents=True)

    command = build_comparison_command(args)
    print(f"Running comparison with command: {' '.join(command)}")
    os.execvp(command[0], command)


if __name__ == "__main__":
    main()
