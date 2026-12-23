"""
Model utility functions for model-aware parameter handling and governance validation.

Reasoning models (GPT-5+, o-series, nano) do not accept the `temperature` parameter
when reasoning is enabled (default: medium). Sending it causes the API to drop or
reject the parameter. This module provides utilities to detect reasoning models,
build request payloads that respect these constraints, execute bounded HTTP 400
reasoning fallbacks, normalize provider-qualified model identifiers, and validate
model governance rules.

For Anthropic Claude models, determinism is controlled via:
- `temperature=0` — no sampling randomness
- `thinking={"type": "disabled"}` — disables adaptive thinking (always-on by default)
- `reasoning_effort="low"` — minimizes reasoning variation
These are applied by ClaudeProvider and can be overridden via env vars:
- `ANTHROPIC_THINKING` (default: '{"type": "disabled"}')
- `ANTHROPIC_REASONING_EFFORT` (default: 'low')

Reference: https://docs.litellm.ai/blog/gpt_6_sol_luna#notes
"""

import logging
import re
from typing import Any, Callable, Dict, List, Optional

_REASONING_INDICATORS: tuple[str, ...] = ("gpt-5", "gpt-6", "o1", "o3", "o4", "nano")

VALIDATED_MODELS_13D: tuple[str, ...] = (
    "gpt-6-luna",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "amazon.nova-lite",
)

VALIDATED_MODEL_REASONING_PROFILE: Dict[str, bool] = {
    "gpt-6-luna": True,
    "gemini-3.5-flash-lite": False,
    "gemini-3.1-flash-lite": False,
    "amazon.nova-lite": False,
}

_REASONING_UNSUPPORTED_MARKERS: tuple[str, ...] = (
    "reasoning_effort",
    "reasoning effort",
    "max_completion_tokens",
)

_BEDROCK_REGION_PREFIX_RE = re.compile(r"^(?:us|eu|apac|global)\.", re.IGNORECASE)
_BEDROCK_REVISION_SUFFIX_RE = re.compile(r"-v\d+$", re.IGNORECASE)
_VENDOR_DOT_PREFIX_RE = re.compile(r"^[a-z]+\.", re.IGNORECASE)


def is_reasoning_model(model_name: str) -> bool:
    """Check if a model is a reasoning model that doesn't accept temperature by default.

    Reasoning models include:
    - GPT-5 family (gpt-5, gpt-5-nano, gpt-5.6, etc.)
    - GPT-6 family (gpt-6-luna, gpt-6-sol, gpt-6-astra, etc.)
    - o-series (o1, o1-mini, o3, o3-mini, o4, o4-mini, etc.)
    - nano variants (any model with "nano" in the name)

    Args:
        model_name: The model name/identifier to check

    Returns:
        True if the model is a reasoning model, False otherwise
    """
    model_lower = model_name.lower()
    return any(indicator in model_lower for indicator in _REASONING_INDICATORS)


def build_chat_params(
    model: str,
    temperature: float,
    max_tokens: int,
    messages: List[Dict[str, Any]],
    stream: bool = False,
) -> Dict[str, Any]:
    """Build a Chat Completions request payload with model-aware parameter handling.

    For reasoning models (gpt-5+, o-series, nano):
      - Sends `reasoning_effort="none"` to disable reasoning for maximum determinism
      - Sends `temperature` alongside it (allowed when reasoning is off)
      - Uses `max_completion_tokens` instead of `max_tokens` (required by reasoning models)

    For non-reasoning models:
      - Includes `temperature` and `max_tokens` as usual

    Args:
        model: Model name/identifier
        temperature: Sampling temperature (sent with reasoning_effort="none" for reasoning models)
        max_tokens: Maximum tokens to generate (sent as max_completion_tokens for reasoning models)
        messages: List of message dicts for the chat completions API
        stream: Whether to stream the response

    Returns:
        A dict ready to be sent as the JSON body of a POST /chat/completions request
    """
    payload: Dict[str, Any] = {
        "model": model,
        "messages": messages,
        "stream": stream,
    }
    if is_reasoning_model(model):
        payload["reasoning_effort"] = "none"
        payload["temperature"] = temperature
        payload["max_completion_tokens"] = max_tokens
    else:
        payload["temperature"] = temperature
        payload["max_tokens"] = max_tokens
    return payload


def is_reasoning_effort_unsupported_error(response_text: str) -> bool:
    """Return True when an HTTP 400 error body indicates unsupported reasoning parameters."""
    lowered = response_text.lower()
    return any(marker in lowered for marker in _REASONING_UNSUPPORTED_MARKERS)


def strip_reasoning_params(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Return a copy of payload without reasoning_effort/temperature, reverting max_tokens."""
    fallback = dict(payload)
    fallback.pop("reasoning_effort", None)
    fallback.pop("temperature", None)
    if "max_completion_tokens" in fallback:
        fallback["max_tokens"] = fallback.pop("max_completion_tokens")
    return fallback


def execute_with_reasoning_fallback(
    payload: Dict[str, Any],
    send_request: Callable[[Dict[str, Any]], Any],
    logger: Optional[logging.Logger] = None,
) -> Any:
    """Execute an LLM HTTP request and retry once only when HTTP 400 rejects reasoning params."""
    response = send_request(payload)
    status_code = getattr(response, "status_code", None)
    response_text = str(getattr(response, "text", "") or "")
    if (
        status_code == 400
        and "reasoning_effort" in payload
        and is_reasoning_effort_unsupported_error(response_text)
    ):
        if logger is not None:
            logger.warning(
                "HTTP 400 rejecting reasoning_effort='none' — retrying once without "
                "reasoning_effort and temperature (model defaults will apply)."
            )
        return send_request(strip_reasoning_params(payload))
    return response


def normalize_model_candidates(model_name: Optional[str]) -> List[str]:
    """Generate ordered unique normalized model identifier candidates.

    Rejects empty/None inputs and path traversal sequences (`..` or `\\`).
    Handles direct names, OpenRouter slash-qualified identifiers with optional
    `:variant` tags, and AWS Bedrock regional/vendor/revision identifiers.

    Args:
        model_name: Raw model identifier from configuration or provider

    Returns:
        Ordered list of unique normalized candidate strings
    """
    if model_name is None:
        return []

    raw = model_name.strip()
    if not raw or ".." in raw or "\\" in raw:
        return []

    candidates: List[str] = []
    seen: set[str] = set()

    def add(value: str) -> None:
        cleaned = value.strip()
        if cleaned and ".." not in cleaned and "\\" not in cleaned and cleaned not in seen:
            seen.add(cleaned)
            candidates.append(cleaned)

    add(raw)
    lowered = raw.lower()
    add(lowered)

    base_variants: List[str] = [raw]
    if lowered != raw:
        base_variants.append(lowered)

    for variant in base_variants:
        current = variant
        if ":" in current:
            current = current.split(":", 1)[0]
            add(current)

        without_region = _BEDROCK_REGION_PREFIX_RE.sub("", current)
        if without_region != current:
            current = without_region
            add(current)

        without_revision = _BEDROCK_REVISION_SUFFIX_RE.sub("", current)
        if without_revision != current:
            current = without_revision
            add(current)

        if "/" in current:
            first_prefix, rest = current.split("/", 1)
            if first_prefix.lower() == "amazon" and rest:
                add(f"amazon.{rest}")
            tail = current.rsplit("/", 1)[-1]
            add(tail)

        without_vendor = _VENDOR_DOT_PREFIX_RE.sub("", current)
        if without_vendor != current:
            add(without_vendor)

    return candidates


def validate_model_governance(
    model_name: Optional[str],
    approved_models: tuple[str, ...],
    pipeline_version: str,
    pipeline_id: str,
    temperature: Optional[float] = 0.0,
    is_multi_model_validated: bool = True,
) -> tuple[bool, List[str]]:
    """Validate a model and temperature configuration against pipeline governance rules.

    Args:
        model_name: Configured model identifier (None or blank returns compliant with no warnings)
        approved_models: Tuple of validated model identifiers for the pipeline
        pipeline_version: Human-readable BCP pipeline version
        pipeline_id: Internal pipeline identifier
        temperature: Sampling temperature configured on the provider
        is_multi_model_validated: Whether multiple models are validated for this pipeline

    Returns:
        Tuple of (is_compliant, warnings)
    """
    if model_name is None or not model_name.strip():
        return (True, [])

    warnings: List[str] = []
    candidates = normalize_model_candidates(model_name)
    approved_lower = {model.lower() for model in approved_models}
    is_approved = any(candidate.lower() in approved_lower for candidate in candidates)

    if not is_approved:
        if not approved_models:
            approved_label = "No validated models configured for this pipeline"
        elif is_multi_model_validated and len(approved_models) > 1:
            approved_label = f"Approved validated models: {', '.join(approved_models)}"
        else:
            approved_label = f"Calibrated reference model: {', '.join(approved_models)}"
        warnings.append(
            f"Model '{model_name}' is not validated for BCP version '{pipeline_version}' "
            f"({pipeline_id}). Score variation (CV) may be high. {approved_label}."
        )

    if temperature is not None and float(temperature) != 0.0:
        warnings.append(
            f"Non-deterministic temperature={temperature} configured for model '{model_name}' "
            f"on BCP version '{pipeline_version}' ({pipeline_id}). Validated baseline requires "
            f"temperature=0; score variation (CV) may be high."
        )

    return (len(warnings) == 0, warnings)
