"""
BCP Calculator SDK Client.

This module provides a Python client for the multi-version BCP Calculator.
"""

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from dotenv import load_dotenv

from ..bcp import SUPPORTED_VERSIONS, BCPCalculator, list_pipelines, resolve_pipeline, setup_logger


class BCPClient:
    """Python SDK for the BCP Calculator."""

    def __init__(
        self,
        log_level: str = "INFO",
        provider: str = "openai",
        version: Optional[str] = None,
        model_name: Optional[str] = None,
        max_workers: int = 5,
    ) -> None:
        """
        Initialize the BCP client.

        Args:
            log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
            provider: LLM provider to use
            version: Optional BCP pipeline version (defaults to BCP_VERSION env var or '13d')
            model_name: Optional model name override for the selected provider
            max_workers: Maximum parallel threads per wave
        """
        load_dotenv()

        self.log_level: int = getattr(logging, log_level.upper())
        self.provider: str = provider
        self.version: Optional[str] = version
        self.model_name: Optional[str] = model_name
        self.max_workers: int = max_workers
        self.logger: logging.Logger = setup_logger(self.log_level)

        resolve_pipeline(version)
        self.calculator = BCPCalculator(
            self.logger,
            provider_name=self.provider,
            max_workers=self.max_workers,
            version=self.version,
            model_name=self.model_name,
        )

    def calculate(
        self,
        story_content: str,
        version: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Calculate BCP for a user story.

        Args:
            story_content: The user story content
            version: Optional BCP pipeline version override for this call

        Returns:
            A dictionary containing the BCP calculation results
        """
        return self.calculator.calculate_bcp(story_content, version=version)

    def calculate_file(
        self,
        file_path: Union[str, Path],
        version: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Calculate BCP for a user story file.

        Args:
            file_path: Path to the user story file
            version: Optional BCP pipeline version override for this call

        Returns:
            A dictionary containing the BCP calculation results
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Story file not found: {file_path}")

        with open(path, "r", encoding="utf-8") as file:
            story_content = file.read()

        return self.calculate(story_content, version=version)

    def batch_calculate(
        self,
        stories_dir: Union[str, Path],
        output_path: Optional[Union[str, Path]] = None,
        file_pattern: str = "*.md",
        version: Optional[str] = None,
    ) -> Dict[str, Dict[str, Any]]:
        """
        Calculate BCP for multiple user story files in a directory.

        Args:
            stories_dir: Directory containing user story files
            output_path: Optional path to save the batch results
            file_pattern: Glob pattern for matching story files (default: *.md)
            version: Optional BCP pipeline version override for all files

        Returns:
            A dictionary mapping file names to their BCP calculation results
        """
        dir_path = Path(stories_dir)
        if not dir_path.is_dir():
            raise NotADirectoryError(f"Not a directory: {stories_dir}")

        results: Dict[str, Dict[str, Any]] = {}
        for file_path in sorted(dir_path.glob(file_pattern)):
            self.logger.info(f"Processing {file_path.name}")
            try:
                results[file_path.name] = self.calculate_file(file_path, version=version)
            except Exception as exc:
                self.logger.error(f"Error processing {file_path.name}: {exc}")
                results[file_path.name] = {"error": str(exc)}

        if output_path:
            out_path = Path(output_path)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            with open(out_path, "w", encoding="utf-8") as file:
                json.dump(results, file, indent=2, ensure_ascii=False)

        return results

    def compare_providers(
        self,
        story_content: str,
        providers: Optional[List[str]] = None,
        version: Optional[str] = None,
        model_name: Optional[str] = None,
    ) -> Dict[str, Dict[str, Any]]:
        """
        Compare BCP calculations between different providers.

        Args:
            story_content: The user story content
            providers: List of providers to compare (defaults to ["openai", "claude"])
            version: Optional BCP pipeline version override
            model_name: Optional model name override

        Returns:
            A dictionary mapping providers to their BCP calculation results
        """
        if providers is None:
            providers = ["openai", "claude"]

        effective_version = version if version is not None else self.version
        effective_model = model_name if model_name is not None else self.model_name
        resolve_pipeline(effective_version)

        results: Dict[str, Dict[str, Any]] = {}
        original_provider = self.provider

        try:
            for provider in providers:
                self.logger.info(f"Using provider: {provider}")
                self.provider = provider
                try:
                    self.calculator = BCPCalculator(
                        self.logger,
                        provider_name=provider,
                        max_workers=self.max_workers,
                        version=effective_version,
                        model_name=effective_model,
                    )
                    results[provider] = self.calculate(story_content, version=effective_version)
                except Exception as exc:
                    self.logger.error(f"Error with provider {provider}: {exc}")
                    results[provider] = {"error": str(exc)}
        finally:
            self.provider = original_provider
            self.calculator = BCPCalculator(
                self.logger,
                provider_name=original_provider,
                max_workers=self.max_workers,
                version=self.version,
                model_name=self.model_name,
            )

        return results

    def compare_versions(
        self,
        story_content: str,
        versions: Optional[List[str]] = None,
    ) -> Dict[str, Dict[str, Any]]:
        """
        Compare BCP calculations across multiple pipeline versions.

        Args:
            story_content: The user story content
            versions: List of BCP versions to compare (defaults to all supported versions)

        Returns:
            A dictionary mapping canonical version names to their BCP calculation results
        """
        requested_versions = list(SUPPORTED_VERSIONS) if versions is None else versions
        resolved_specs = [resolve_pipeline(ver) for ver in requested_versions]

        results: Dict[str, Dict[str, Any]] = {}
        for spec in resolved_specs:
            self.logger.info(f"Calculating BCP with version: {spec.version}")
            results[spec.version] = self.calculate(story_content, version=spec.version)

        return results

    @staticmethod
    def list_versions() -> List[Dict[str, Any]]:
        """Return metadata dictionaries for all supported BCP pipeline versions."""
        return list_pipelines()
