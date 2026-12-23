"""Unit tests for model_utils — reasoning detection, chat params, normalization, and governance."""

import pytest

from bcp.model_utils import (
    VALIDATED_MODEL_REASONING_PROFILE,
    VALIDATED_MODELS_13D,
    build_chat_params,
    execute_with_reasoning_fallback,
    is_reasoning_effort_unsupported_error,
    is_reasoning_model,
    normalize_model_candidates,
    strip_reasoning_params,
    validate_model_governance,
)


@pytest.mark.parametrize(
    "model",
    [
        "gpt-5-nano",
        "gpt-5",
        "gpt-5.6",
        "gpt-6-luna",
        "gpt-6-sol",
        "gpt-6-astra",
        "openai.gpt-5.6-luna",
        "openai/gpt-6-luna",
        "o1",
        "o1-mini",
        "o3",
        "o3-mini",
        "o4",
        "o4-mini",
    ],
)
def test_is_reasoning_model_true(model: str) -> None:
    assert is_reasoning_model(model) is True


@pytest.mark.parametrize(
    "model",
    [
        "gpt-4o",
        "gpt-4o-mini",
        "claude-sonnet-4-6",
        "anthropic.claude-sonnet-4-6",
        "llama3.1:8b",
        "Qwen/Qwen3.8-27B:novita",
        "zai-org/GLM-5.2:novita",
        "mistral-small",
    ],
)
def test_is_reasoning_model_false(model: str) -> None:
    assert is_reasoning_model(model) is False


def test_build_chat_params_reasoning_model() -> None:
    payload = build_chat_params(
        model="gpt-6-luna",
        temperature=0,
        max_tokens=4096,
        messages=[{"role": "user", "content": "Hello"}],
    )
    assert payload["model"] == "gpt-6-luna"
    assert payload["messages"] == [{"role": "user", "content": "Hello"}]
    assert payload["stream"] is False
    assert payload["reasoning_effort"] == "none"
    assert payload["temperature"] == 0
    assert payload["max_completion_tokens"] == 4096
    assert "max_tokens" not in payload


def test_build_chat_params_non_reasoning_model() -> None:
    payload = build_chat_params(
        model="gpt-4o",
        temperature=0,
        max_tokens=2048,
        messages=[{"role": "user", "content": "Hello"}],
    )
    assert payload["model"] == "gpt-4o"
    assert payload["temperature"] == 0
    assert payload["max_tokens"] == 2048
    assert payload["stream"] is False


def test_build_chat_params_stream_true() -> None:
    payload = build_chat_params(
        model="gpt-6-luna",
        temperature=0,
        max_tokens=4096,
        messages=[{"role": "user", "content": "Hello"}],
        stream=True,
    )
    assert payload["stream"] is True


def test_build_chat_params_claude() -> None:
    payload = build_chat_params(
        model="claude-sonnet-4-6",
        temperature=0,
        max_tokens=4096,
        messages=[{"role": "user", "content": "Hello"}],
    )
    assert payload["temperature"] == 0
    assert payload["max_tokens"] == 4096


def test_validated_models_13d_constant() -> None:
    assert VALIDATED_MODELS_13D == (
        "gpt-6-luna",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "amazon.nova-lite",
    )


@pytest.mark.parametrize(
    ("raw_model", "expected_candidate"),
    [
        ("gpt-6-luna", "gpt-6-luna"),
        ("GPT-6-LUNA", "gpt-6-luna"),
        ("openai/gpt-6-luna", "gpt-6-luna"),
        ("openai/gpt-6-luna:free", "gpt-6-luna"),
        ("openai.gpt-6-luna", "gpt-6-luna"),
        ("us.openai.gpt-6-luna", "gpt-6-luna"),
        ("us.openai.gpt-6-luna-v1:0", "gpt-6-luna"),
        ("gemini-3.5-flash-lite", "gemini-3.5-flash-lite"),
        ("google/gemini-3.5-flash-lite", "gemini-3.5-flash-lite"),
        ("google/gemini-3.5-flash-lite:free", "gemini-3.5-flash-lite"),
        ("gemini-3.1-flash-lite", "gemini-3.1-flash-lite"),
        ("google/gemini-3.1-flash-lite", "gemini-3.1-flash-lite"),
        ("amazon.nova-lite", "amazon.nova-lite"),
        ("amazon/nova-lite", "amazon.nova-lite"),
        ("amazon/nova-lite:free", "amazon.nova-lite"),
        ("us.amazon.nova-lite-v1:0", "amazon.nova-lite"),
        ("eu.amazon.nova-lite-v1:0", "amazon.nova-lite"),
        ("apac.amazon.nova-lite-v1:0", "amazon.nova-lite"),
        ("global.amazon.nova-lite-v1:0", "amazon.nova-lite"),
        ("amazon.nova-lite-v1:0", "amazon.nova-lite"),
        ("US.Amazon.Nova-Lite-v1:0", "amazon.nova-lite"),
    ],
)
def test_normalize_model_candidates_approved_formats(
    raw_model: str, expected_candidate: str
) -> None:
    candidates = normalize_model_candidates(raw_model)
    assert expected_candidate in candidates
    assert len(candidates) == len(set(candidates))


def test_normalize_model_candidates_gpt_5_6_does_not_collide_with_gpt_6() -> None:
    candidates = normalize_model_candidates("openai.gpt-5.6-luna")
    assert "openai.gpt-5.6-luna" in candidates
    assert "gpt-5.6-luna" in candidates
    assert "gpt-6-luna" not in candidates


@pytest.mark.parametrize(
    "invalid_model",
    [
        None,
        "",
        "   ",
        "../../gpt-6-luna",
        "../../etc/passwd",
        "a\\b",
        "openai\\gpt-6-luna",
        "foo/../gpt-6-luna",
    ],
)
def test_normalize_model_candidates_rejects_empty_and_traversal(
    invalid_model: str | None,
) -> None:
    assert normalize_model_candidates(invalid_model) == []


@pytest.mark.parametrize(
    "model_name",
    [
        "gpt-6-luna",
        "openai/gpt-6-luna",
        "openai/gpt-6-luna:free",
        "us.openai.gpt-6-luna-v1:0",
        "gemini-3.5-flash-lite",
        "google/gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "amazon.nova-lite",
        "amazon/nova-lite",
        "us.amazon.nova-lite-v1:0",
    ],
)
def test_validate_model_governance_approved_at_zero_temperature(model_name: str) -> None:
    is_compliant, warnings = validate_model_governance(
        model_name=model_name,
        approved_models=VALIDATED_MODELS_13D,
        pipeline_version="13d",
        pipeline_id="thirteen",
        temperature=0.0,
        is_multi_model_validated=True,
    )
    assert is_compliant is True
    assert warnings == []


@pytest.mark.parametrize(
    "model_name",
    [
        "claude-sonnet-4-6",
        "openai.gpt-5.6-luna",
        "zai-org/GLM-5.2:novita",
        "llama3.1:8b",
    ],
)
def test_validate_model_governance_unapproved_models_emit_warning(model_name: str) -> None:
    is_compliant, warnings = validate_model_governance(
        model_name=model_name,
        approved_models=VALIDATED_MODELS_13D,
        pipeline_version="13d",
        pipeline_id="thirteen",
        temperature=0.0,
        is_multi_model_validated=True,
    )
    assert is_compliant is False
    assert len(warnings) == 1
    assert "not validated" in warnings[0]
    assert "CV" in warnings[0]
    assert "Approved validated models:" in warnings[0]
    for approved in VALIDATED_MODELS_13D:
        assert approved in warnings[0]


def test_validate_model_governance_single_calibrated_reference_label() -> None:
    is_compliant, warnings = validate_model_governance(
        model_name="claude-sonnet-4-6",
        approved_models=("gpt-6-luna",),
        pipeline_version="simplified",
        pipeline_id="bcp-simplified",
        temperature=0.0,
        is_multi_model_validated=False,
    )
    assert is_compliant is False
    assert len(warnings) == 1
    assert "Calibrated reference model: gpt-6-luna" in warnings[0]


def test_validate_model_governance_nonzero_temperature_warns() -> None:
    is_compliant, warnings = validate_model_governance(
        model_name="gpt-6-luna",
        approved_models=VALIDATED_MODELS_13D,
        pipeline_version="13d",
        pipeline_id="thirteen",
        temperature=0.7,
        is_multi_model_validated=True,
    )
    assert is_compliant is False
    assert len(warnings) == 1
    assert "temperature=0.7" in warnings[0]
    assert "CV" in warnings[0]


def test_validate_model_governance_unapproved_and_nonzero_temperature_returns_two_warnings() -> (
    None
):
    is_compliant, warnings = validate_model_governance(
        model_name="claude-sonnet-4-6",
        approved_models=VALIDATED_MODELS_13D,
        pipeline_version="13d",
        pipeline_id="thirteen",
        temperature=0.5,
        is_multi_model_validated=True,
    )
    assert is_compliant is False
    assert len(warnings) == 2


@pytest.mark.parametrize("empty_model", [None, "", "   "])
def test_validate_model_governance_gracefully_handles_empty_model(
    empty_model: str | None,
) -> None:
    is_compliant, warnings = validate_model_governance(
        model_name=empty_model,
        approved_models=VALIDATED_MODELS_13D,
        pipeline_version="13d",
        pipeline_id="thirteen",
        temperature=0.7,
        is_multi_model_validated=True,
    )
    assert is_compliant is True
    assert warnings == []


def test_is_reasoning_model_matches_every_validated_13d_model() -> None:
    assert set(VALIDATED_MODEL_REASONING_PROFILE.keys()) == set(VALIDATED_MODELS_13D)
    for model_name in VALIDATED_MODELS_13D:
        assert is_reasoning_model(model_name) is VALIDATED_MODEL_REASONING_PROFILE[model_name]


def test_validate_model_governance_with_empty_approved_models_and_pipeline_default_fallback() -> (
    None
):
    from bcp.pipelines import PIPELINES

    is_compliant_empty, warnings_empty = validate_model_governance(
        model_name="gpt-6-luna",
        approved_models=(),
        pipeline_version="custom",
        pipeline_id="custom-v1",
        temperature=0.0,
        is_multi_model_validated=False,
    )
    assert is_compliant_empty is False
    assert len(warnings_empty) == 1
    assert "No validated models configured for this pipeline" in warnings_empty[0]

    for version in ("simplified-v2", "simplified-v1", "independent", "fp-snap"):
        spec = PIPELINES[version]
        assert spec.validated_models == ()
        assert spec.approved_models == (spec.default_model,)
        ok, warn = validate_model_governance(
            model_name=spec.default_model,
            approved_models=spec.approved_models,
            pipeline_version=spec.version,
            pipeline_id=spec.pipeline_id,
            temperature=0.0,
            is_multi_model_validated=bool(spec.validated_models),
        )
        assert ok is True
        assert warn == []


def test_execute_with_reasoning_fallback_behavior() -> None:
    import logging
    from types import SimpleNamespace

    assert is_reasoning_effort_unsupported_error('{"error": "reasoning_effort not supported"}')
    assert is_reasoning_effort_unsupported_error("Unknown parameter: max_completion_tokens")
    assert not is_reasoning_effort_unsupported_error('{"error": "context_length_exceeded"}')

    original_payload = {
        "model": "gpt-6-luna",
        "messages": [{"role": "user", "content": "hi"}],
        "reasoning_effort": "none",
        "temperature": 0,
        "max_completion_tokens": 4096,
    }
    stripped = strip_reasoning_params(original_payload)
    assert "reasoning_effort" not in stripped
    assert "temperature" not in stripped
    assert "max_completion_tokens" not in stripped
    assert stripped["max_tokens"] == 4096
    assert "reasoning_effort" in original_payload

    unrelated_calls = []

    def send_unrelated_400(req_payload: dict) -> SimpleNamespace:
        unrelated_calls.append(dict(req_payload))
        return SimpleNamespace(status_code=400, text='{"error": "context_length_exceeded"}')

    resp_unrelated = execute_with_reasoning_fallback(
        payload=original_payload,
        send_request=send_unrelated_400,
        logger=logging.getLogger("test"),
    )
    assert resp_unrelated.status_code == 400
    assert len(unrelated_calls) == 1

    double_400_calls = []

    def send_reasoning_400_twice(req_payload: dict) -> SimpleNamespace:
        double_400_calls.append(dict(req_payload))
        return SimpleNamespace(status_code=400, text='{"error": "reasoning_effort unsupported"}')

    resp_double = execute_with_reasoning_fallback(
        payload=original_payload,
        send_request=send_reasoning_400_twice,
        logger=logging.getLogger("test"),
    )
    assert resp_double.status_code == 400
    assert len(double_400_calls) == 2
    assert "reasoning_effort" not in double_400_calls[1]
