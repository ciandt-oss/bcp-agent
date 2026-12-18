"""Unit tests for PromptHandler — loading, overrides, sanitization, rendering, and parsing."""

import logging
import os
from pathlib import Path
from typing import Any, Dict

import pytest

from bcp.logger import setup_logger
from bcp.prompt_handler import PromptHandler, sanitize_text, sanitize_value


class FakeProvider:
    def __init__(self, response_text: str, model_name: str = "") -> None:
        self.response_text = response_text
        self.model_name = model_name
        self.last_prompt: str = ""

    def invoke(self, prompt: str) -> str:
        self.last_prompt = prompt
        return self.response_text


@pytest.fixture
def logger() -> logging.Logger:
    return setup_logger(logging.DEBUG)


def test_render_prompt(logger: logging.Logger) -> None:
    handler = PromptHandler(logger, provider_name="openai")
    template = "Hello {{ name }}"
    rendered = handler.render_prompt(template, {"name": "World"})
    assert rendered == "Hello World"


def test_prepare_story_variables() -> None:
    story_content = "Login Feature\nAs a user I want to log in."
    variables = PromptHandler.prepare_story_variables(story_content)
    assert "story" in variables
    assert "input" in variables
    assert variables["story"]["key"] == "Login Feature"
    assert variables["story"]["summary"] == "Login Feature"
    assert "Login Feature" in variables["story"]["description"]
    assert "As a user" in variables["story"]["description"]
    assert variables["input"] == variables["story"]
    assert variables["input"] is not variables["story"]


def test_prepare_story_variables_empty() -> None:
    variables = PromptHandler.prepare_story_variables("")
    assert variables["story"]["key"] == "Unnamed Story"
    assert variables["story"]["summary"] == "Unnamed Story"
    assert variables["story"]["description"] == ""
    assert variables["input"] == variables["story"]


@pytest.mark.parametrize("raw_story", ["   \n\t\n  ", "\x00\x07\x0b\x0c\x1f"])
def test_prepare_story_variables_whitespace_or_control_only(raw_story: str) -> None:
    variables = PromptHandler.prepare_story_variables(raw_story)
    assert variables["story"]["key"] == "Unnamed Story"
    assert variables["story"]["summary"] == "Unnamed Story"
    assert variables["story"]["description"] == ""
    assert variables["input"]["key"] == "Unnamed Story"


def test_prepare_story_variables_sanitizes_quotes_line_endings_and_controls() -> None:
    raw_story = (
        "\r\n\n  \u201cSmart Title\u201d \x00\x07 \r\n"
        "It\u2019s \u2018clean\u2019\x1f\rNext\tline"
    )
    variables = PromptHandler.prepare_story_variables(raw_story)
    assert variables["story"]["key"] == '"Smart Title"'
    assert variables["story"]["summary"] == '"Smart Title"'
    assert variables["story"]["description"] == "\"Smart Title\"  \nIt's 'clean'\nNext\tline"
    assert "\r" not in variables["story"]["description"]
    assert "\x00" not in variables["story"]["description"]
    assert "\x07" not in variables["story"]["description"]
    assert "\x1f" not in variables["story"]["description"]


def test_sanitize_text_and_sanitize_value() -> None:
    assert sanitize_text("\u201cHi\u201d \u2018there\u2019\r\n\x00\x08\x0b\x0c\x0e\x1f\t!") == (
        "\"Hi\" 'there'\n\t!"
    )
    assert sanitize_value(None) == ""
    assert sanitize_value(42) == 42
    assert isinstance(sanitize_value(42), int)
    assert sanitize_value(3.5) == 3.5
    assert isinstance(sanitize_value(3.5), float)
    assert sanitize_value(True) is True
    assert sanitize_value(
        {"a": "\u201cquoted\u201d\r\n\x00", "b": None, "c": [1, 2.5, "\u2019x\x07"]}
    ) == {"a": '"quoted"\n', "b": "", "c": [1, 2.5, "'x"]}


def test_load_prompt_subdirectory(logger: logging.Logger) -> None:
    """Verify that prompt files in subdirectories can be loaded."""
    handler = PromptHandler(logger, provider_name="openai")
    content = handler.load_prompt("thirteen/functional/business-rules.md")
    assert "business" in content.lower() or "rule" in content.lower()
    assert len(content) > 100


@pytest.mark.parametrize(
    "model_name",
    [
        "gpt-6-luna",
        "openai/gpt-6-luna:free",
        "us.openai.gpt-6-luna",
        "us.openai.gpt-6-luna-v1:0",
    ],
)
def test_load_prompt_resolves_gpt_6_luna_override(logger: logging.Logger, model_name: str) -> None:
    handler = PromptHandler(logger, provider_name="openai", model_name=model_name)
    prompts_root = Path(handler.prompts_dir)
    canonical = (prompts_root / "thirteen/functional/business-rules.md").read_text(encoding="utf-8")
    override = (
        prompts_root / "thirteen/overrides/gpt-6-luna/functional/business-rules.md"
    ).read_text(encoding="utf-8")
    assert override != canonical

    loaded = handler.load_prompt("thirteen/functional/business-rules.md")
    assert loaded == override


@pytest.mark.parametrize(
    "model_name",
    [
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "amazon.nova-lite",
        "claude-sonnet-4-6",
        "openai.gpt-5.6-luna",
    ],
)
def test_load_prompt_uses_canonical_for_other_models(
    logger: logging.Logger, model_name: str
) -> None:
    handler = PromptHandler(logger, provider_name="openai", model_name=model_name)
    prompts_root = Path(handler.prompts_dir)
    canonical = (prompts_root / "thirteen/functional/business-rules.md").read_text(encoding="utf-8")

    loaded = handler.load_prompt("thirteen/functional/business-rules.md")
    assert loaded == canonical


def test_load_prompt_model_name_traversal_falls_back_to_canonical(
    logger: logging.Logger,
) -> None:
    handler = PromptHandler(logger, provider_name="openai", model_name="gemini-3.5-flash-lite")
    prompts_root = Path(handler.prompts_dir)
    canonical = (prompts_root / "thirteen/functional/business-rules.md").read_text(encoding="utf-8")

    loaded = handler.load_prompt(
        "thirteen/functional/business-rules.md", model_name="../../gpt-6-luna"
    )
    assert loaded == canonical


@pytest.mark.parametrize(
    "bad_path",
    [
        "../../etc/passwd",
        "",
        "thirteen\\functional\\business-rules.md",
        "/etc/passwd",
    ],
)
def test_load_prompt_rejects_path_traversal_and_invalid_paths(
    logger: logging.Logger, bad_path: str
) -> None:
    handler = PromptHandler(logger, provider_name="openai")
    with pytest.raises(ValueError, match="Prompt path escapes prompts directory"):
        handler.load_prompt(bad_path)


def test_load_prompt_missing_file_raises_file_not_found(logger: logging.Logger) -> None:
    handler = PromptHandler(logger, provider_name="openai")
    with pytest.raises(FileNotFoundError, match="Prompt file not found"):
        handler.load_prompt("thirteen/functional/non-existent-prompt.md")


def test_prompt_handler_accepts_injected_provider_and_overrides_without_env_mutation(
    logger: logging.Logger, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENAI_MODEL_NAME", "gpt-6-luna")
    monkeypatch.setenv("OPENAI_API_KEY", "env-key")

    handler = PromptHandler(
        logger,
        provider_name="openai",
        model_name="gemini-3.5-flash-lite",
        api_key="per-call-key",
    )
    assert handler.provider.model_name == "gemini-3.5-flash-lite"
    assert getattr(handler.provider, "api_key") == "per-call-key"
    assert os.environ["OPENAI_MODEL_NAME"] == "gpt-6-luna"
    assert os.environ["OPENAI_API_KEY"] == "env-key"

    injected = FakeProvider('{"score": 1}', model_name="amazon.nova-lite")
    handler_with_injected = PromptHandler(logger, provider=injected)  # type: ignore[arg-type]
    assert handler_with_injected.provider is injected


def test_process_prompt_with_story_dict(
    logger: logging.Logger, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that story dict variables are rendered correctly in prompts."""
    response = '{"score": 5, "dimension": "business_rules"}'
    handler = PromptHandler(logger, provider_name="openai")
    handler.provider = FakeProvider(response)  # type: ignore[assignment]
    monkeypatch.setattr(
        handler,
        "load_prompt",
        lambda f: "Story: {{ story.summary }}\nDesc: {{ story.description }}",
    )

    story_vars = PromptHandler.prepare_story_variables("My Story\nContent here")
    out = handler.process_prompt("any", story_vars)
    assert out["score"] == 5


def test_process_prompt_with_bindings_and_sanitization(
    logger: logging.Logger, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that binding values are sanitized while preserving numeric values."""
    response = '{"score": 10, "dimension": "aggregator"}'
    fake = FakeProvider(response)
    handler = PromptHandler(logger, provider_name="openai")
    handler.provider = fake  # type: ignore[assignment]
    monkeypatch.setattr(
        handler,
        "load_prompt",
        lambda f: (
            "BR: {{ dim_business_rules }} IE: {{ dim_interface_elements }} "
            "NOTE: {{ note }} EMPTY: [{{ missing }}] SUM: {{ dim_business_rules + 2 }}"
        ),
    )

    bindings: Dict[str, Any] = {
        "dim_business_rules": 5,
        "dim_interface_elements": 8.5,
        "note": "\u201cRule\u201d\r\n\x00OK",
        "missing": None,
    }
    out = handler.process_prompt("aggregator", {}, bindings=bindings)
    assert out["score"] == 10
    assert 'NOTE: "Rule"\nOK' in fake.last_prompt
    assert "EMPTY: []" in fake.last_prompt
    assert "SUM: 7" in fake.last_prompt
    assert "IE: 8.5" in fake.last_prompt


def test_process_prompt_codeblock_json(
    logger: logging.Logger, monkeypatch: pytest.MonkeyPatch
) -> None:
    response = '```json\n{\n  "score": 5,\n  "dimension": "test"\n}\n```'
    handler = PromptHandler(logger, provider_name="openai")
    handler.provider = FakeProvider(response)  # type: ignore[assignment]
    monkeypatch.setattr(handler, "load_prompt", lambda f: "X")
    out = handler.process_prompt("any", {})
    assert out["score"] == 5
    assert out["dimension"] == "test"


def test_process_prompt_plain_json(logger: logging.Logger, monkeypatch: pytest.MonkeyPatch) -> None:
    response = '{\n  "score": 7,\n  "dimension": "test"\n}'
    handler = PromptHandler(logger, provider_name="openai")
    handler.provider = FakeProvider(response)  # type: ignore[assignment]
    monkeypatch.setattr(handler, "load_prompt", lambda f: "X")
    out = handler.process_prompt("any", {})
    assert out["score"] == 7


def test_process_prompt_json_array(logger: logging.Logger, monkeypatch: pytest.MonkeyPatch) -> None:
    response = '[{"Rule": "R1", "Score": 3}, {"Rule": "R2", "Score": 5}]'
    handler = PromptHandler(logger, provider_name="openai")
    handler.provider = FakeProvider(response)  # type: ignore[assignment]
    monkeypatch.setattr(handler, "load_prompt", lambda f: "X")
    out = handler.process_prompt("any", {})
    assert "items" in out
    assert len(out["items"]) == 2


def test_process_prompt_raw_text(logger: logging.Logger, monkeypatch: pytest.MonkeyPatch) -> None:
    response = "No JSON here"
    handler = PromptHandler(logger, provider_name="openai")
    handler.provider = FakeProvider(response)  # type: ignore[assignment]
    monkeypatch.setattr(handler, "load_prompt", lambda f: "X")
    out = handler.process_prompt("any", {})
    assert out["raw_response"] == "No JSON here"


def test_extract_json_variants(logger: logging.Logger) -> None:
    handler = PromptHandler(logger, provider_name="openai")
    s1 = '```json\n{"score":1}\n```'
    assert handler._extract_json_from_response(s1) == '{"score":1}'
    s2 = '```\n{"score":2}\n```'
    assert handler._extract_json_from_response(s2) == '{"score":2}'
    s3 = "no json"
    assert handler._extract_json_from_response(s3) is None


def test_extract_balanced_json() -> None:
    assert PromptHandler._extract_balanced_json('prefix {"a": 1} suffix') == '{"a": 1}'
    assert PromptHandler._extract_balanced_json('{"a": {"b": 2}}') == '{"a": {"b": 2}}'
    assert PromptHandler._extract_balanced_json("[1, 2, 3]") == "[1, 2, 3]"
    assert (
        PromptHandler._extract_balanced_json('{"a": "hello {world}"}') == '{"a": "hello {world}"}'
    )
    assert (
        PromptHandler._extract_balanced_json('{"a": "escaped \\"quote\\""}')
        == '{"a": "escaped \\"quote\\""}'
    )
    assert PromptHandler._extract_balanced_json("no json here") is None


def test_parse_response_edge_cases(logger: logging.Logger) -> None:
    handler = PromptHandler(logger, provider_name="openai")
    assert handler._parse_response("") == {"raw_response": ""}
    assert handler._parse_response("   ") == {"raw_response": ""}
    assert handler._parse_response('prefix {"score": 4} suffix') == {"score": 4}
    assert handler._parse_response("prefix [1, 2] suffix") == {"items": [1, 2]}
    assert handler._parse_response('```json\nnot-json\n```\n{"score": 9}') == {"score": 9}
    assert handler._parse_response("```json\n{invalid}\n```") == {
        "raw_response": "```json\n{invalid}\n```"
    }
    assert handler._parse_response('```json\n[{"a": 1}]\n```') == {"items": [{"a": 1}]}
    assert handler._parse_response("prefix {unclosed") == {"raw_response": "prefix {unclosed"}


def test_load_prompt_top_level_and_absolute_model_candidate(
    logger: logging.Logger, tmp_path: Path
) -> None:
    handler = PromptHandler(logger, provider_name="openai")
    top_level = tmp_path / "root.md"
    top_level.write_text("root template", encoding="utf-8")
    handler.prompts_dir = str(tmp_path)
    assert handler.load_prompt("root.md") == "root template"

    sub = tmp_path / "thirteen" / "functional"
    sub.mkdir(parents=True)
    (sub / "business-rules.md").write_text("canonical", encoding="utf-8")
    assert (
        handler.load_prompt("thirteen/functional/business-rules.md", model_name="/etc/passwd")
        == "canonical"
    )


def test_render_prompt_error_and_sanitize_passthrough(logger: logging.Logger) -> None:
    handler = PromptHandler(logger, provider_name="openai")
    with pytest.raises(Exception):
        handler.render_prompt("{% if unclosed", {})
    sentinel = object()
    assert sanitize_value(sentinel) is sentinel
