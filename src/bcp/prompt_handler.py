"""
Prompt Handler for BCP Calculator

This module handles loading, sanitizing, rendering, and processing prompts for the
BCP Calculator across all supported pipelines, including model-specific overrides,
story/input dict variables, pipeline bindings, and robust JSON extraction.
"""

import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, Optional

from jinja2 import Template

from .llm_providers import LLMProvider, get_provider
from .model_utils import normalize_model_candidates

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_QUOTE_TRANSLATION = str.maketrans(
    {
        "\u201c": '"',
        "\u201d": '"',
        "\u2018": "'",
        "\u2019": "'",
    }
)


def sanitize_text(text: str) -> str:
    """Normalize curly quotes, line endings, and strip disallowed ASCII control characters."""
    normalized = text.translate(_QUOTE_TRANSLATION)
    normalized = normalized.replace("\r\n", "\n").replace("\r", "\n")
    return _CONTROL_CHARS_RE.sub("", normalized)


def sanitize_value(value: Any) -> Any:
    """Recursively sanitize prompt binding values while preserving numeric and boolean types."""
    if value is None:
        return ""
    if isinstance(value, str):
        return sanitize_text(value)
    if isinstance(value, dict):
        return {key: sanitize_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [sanitize_value(item) for item in value]
    if isinstance(value, (bool, int, float)):
        return value
    return value


class PromptHandler:
    """Handler for loading and processing prompts."""

    def __init__(
        self,
        logger: logging.Logger,
        provider_name: str = "openai",
        model_name: Optional[str] = None,
        provider: Optional[LLMProvider] = None,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        flow_tenant: Optional[str] = None,
        flow_agent: Optional[str] = None,
        region: Optional[str] = None,
    ) -> None:
        """Initialize the prompt handler with an explicit provider or per-call overrides."""
        self.logger = logger
        current_dir = os.path.dirname(os.path.abspath(__file__))
        self.prompts_dir = os.path.join(current_dir, "prompts")
        if provider is not None:
            self.provider = provider
        else:
            self.provider = get_provider(
                provider_name,
                logger,
                model_name=model_name,
                api_key=api_key,
                base_url=base_url,
                flow_tenant=flow_tenant,
                flow_agent=flow_agent,
                region=region,
            )

    def load_prompt(self, prompt_file: str, model_name: Optional[str] = None) -> str:
        """Load a prompt template from file, applying a model-specific override when present."""
        prompts_root = Path(self.prompts_dir).resolve()
        if not prompt_file or "\\" in prompt_file or Path(prompt_file).is_absolute():
            raise ValueError(f"Prompt path escapes prompts directory: {prompt_file}")

        canonical_path = (prompts_root / prompt_file).resolve()
        if not canonical_path.is_relative_to(prompts_root):
            raise ValueError(f"Prompt path escapes prompts directory: {prompt_file}")

        if not canonical_path.is_file():
            raise FileNotFoundError(f"Prompt file not found: {prompt_file}")

        effective_model = (
            model_name if model_name is not None else getattr(self.provider, "model_name", None)
        )

        normalized_prompt_file = prompt_file.strip("/")
        if "/" in normalized_prompt_file:
            family, sub_path = normalized_prompt_file.split("/", 1)
            for candidate in normalize_model_candidates(effective_model):
                if Path(candidate).is_absolute():
                    continue
                override_path = (
                    prompts_root / family / "overrides" / candidate / sub_path
                ).resolve()
                if override_path.is_relative_to(prompts_root) and override_path.is_file():
                    self.logger.debug(f"Loading model override prompt from {override_path}")
                    with open(override_path, "r", encoding="utf-8") as file:
                        return file.read()

        self.logger.debug(f"Loading prompt from {canonical_path}")
        with open(canonical_path, "r", encoding="utf-8") as file:
            return file.read()

    def render_prompt(self, prompt_template: str, variables: Dict[str, Any]) -> str:
        """Render a prompt template with variables using Jinja2."""
        self.logger.debug(f"Rendering prompt with variables: {list(variables.keys())}")

        try:
            template = Template(prompt_template)
            return str(template.render(**variables))
        except Exception as e:
            self.logger.error(f"Error rendering prompt: {str(e)}")
            raise

    @staticmethod
    def prepare_story_variables(story_content: str) -> Dict[str, Any]:
        """Parse and sanitize raw story content into story and input dict variables."""
        cleaned = sanitize_text(story_content)
        first_line = next(
            (line.strip() for line in cleaned.split("\n") if line.strip()),
            "Unnamed Story",
        )
        description = cleaned.strip()

        story_obj: Dict[str, str] = {
            "key": first_line,
            "summary": first_line,
            "description": description,
        }

        return {
            "story": story_obj,
            "input": dict(story_obj),
        }

    def process_prompt(
        self,
        prompt_file: str,
        variables: Dict[str, Any],
        bindings: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Process a prompt template with variables, sanitized bindings, and the LLM provider."""
        self.logger.info(f"Processing prompt: {prompt_file}")

        prompt_template = self.load_prompt(prompt_file)

        render_vars: Dict[str, Any] = dict(variables)
        if bindings:
            render_vars.update({key: sanitize_value(val) for key, val in bindings.items()})

        rendered_prompt = self.render_prompt(prompt_template, render_vars)

        response = self.provider.invoke(rendered_prompt)

        return self._parse_response(response)

    def _parse_response(self, response: str) -> Dict[str, Any]:
        """Parse the LLM response into a Python dict using multi-strategy JSON extraction."""
        if not response or not response.strip():
            self.logger.warning("Empty response from LLM")
            return {"raw_response": ""}

        stripped = response.strip()

        try:
            result = json.loads(stripped)
            if isinstance(result, (dict, list)):
                return result if isinstance(result, dict) else {"items": result}
        except json.JSONDecodeError:
            pass

        json_content = self._extract_json_from_response(response)
        if json_content:
            try:
                result = json.loads(json_content)
                if isinstance(result, (dict, list)):
                    return result if isinstance(result, dict) else {"items": result}
            except json.JSONDecodeError:
                pass

        json_str = self._extract_balanced_json(stripped)
        if json_str:
            try:
                result = json.loads(json_str)
                if isinstance(result, (dict, list)):
                    return result if isinstance(result, dict) else {"items": result}
            except json.JSONDecodeError:
                pass

        self.logger.warning("Response is not valid JSON, returning raw text")
        return {"raw_response": response}

    def _extract_json_from_response(self, response: str) -> Optional[str]:
        """Extract JSON content from markdown code blocks."""
        match = re.search(r"```json\s*\n(.*?)\n```", response, re.DOTALL)
        if match:
            return match.group(1).strip()

        match = re.search(r"```\s*\n(\{.*?\}|\[.*?\])\s*\n```", response, re.DOTALL)
        if match:
            return match.group(1).strip()

        return None

    @staticmethod
    def _extract_balanced_json(text: str) -> Optional[str]:
        """Find the first balanced JSON object or array in a string."""
        for start_char, end_char in [("{", "}"), ("[", "]")]:
            start_idx = text.find(start_char)
            if start_idx == -1:
                continue

            depth = 0
            in_string = False
            escape_next = False

            for i in range(start_idx, len(text)):
                ch = text[i]

                if escape_next:
                    escape_next = False
                    continue

                if ch == "\\":
                    escape_next = True
                    continue

                if ch == '"':
                    in_string = not in_string
                    continue

                if in_string:
                    continue

                if ch == start_char:
                    depth += 1
                elif ch == end_char:
                    depth -= 1
                    if depth == 0:
                        return text[start_idx : i + 1]

        return None
