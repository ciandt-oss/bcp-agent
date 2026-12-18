from pathlib import Path
from typing import Dict, List, Set

import pytest
from jinja2 import Environment, StrictUndefined

from bcp.pipelines import (
    DEFAULT_VERSION,
    PIPELINES,
    SUPPORTED_VERSIONS,
    BindingSpec,
    PipelineSpec,
    list_pipelines,
    resolve_pipeline,
)

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "src" / "bcp" / "prompts"


def _compute_waves(pipeline: PipelineSpec) -> List[List[str]]:
    cell_names = {cell.name for cell in pipeline.cells}
    remaining = {cell.name: cell for cell in pipeline.cells}
    completed: Set[str] = set()
    waves: List[List[str]] = []

    while remaining:
        ready: List[str] = []
        for name, cell in remaining.items():
            deps: Set[str] = set()
            for binding in cell.bindings:
                for upstream in binding.upstream_cells():
                    assert upstream in cell_names, (
                        f"Pipeline '{pipeline.version}' cell '{name}' references "
                        f"unknown upstream cell '{upstream}'"
                    )
                    deps.add(upstream)
            if deps.issubset(completed):
                ready.append(name)

        assert ready, f"Cycle detected in pipeline '{pipeline.version}': {sorted(remaining)}"
        waves.append(ready)
        for name in ready:
            completed.add(name)
            del remaining[name]

    return waves


def test_resolve_pipeline_default_when_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BCP_VERSION", raising=False)
    pipeline = resolve_pipeline()
    assert pipeline.version == DEFAULT_VERSION == "13d"
    assert pipeline.pipeline_id == "bcp-calculator-13dimensions-v2"


def test_resolve_pipeline_env_var_precedence(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BCP_VERSION", "simplified-v2")
    assert resolve_pipeline().version == "simplified-v2"
    assert resolve_pipeline(None).version == "simplified-v2"
    assert resolve_pipeline("   ").version == "simplified-v2"
    assert resolve_pipeline("fp-snap").version == "fp-snap"


def test_resolve_pipeline_whitespace_env_falls_back_to_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BCP_VERSION", "   ")
    assert resolve_pipeline("  ").version == "13d"


@pytest.mark.parametrize(
    ("raw_version", "expected_version"),
    [
        ("13d", "13d"),
        ("13D", "13d"),
        ("thirteen", "13d"),
        ("13d-v2", "13d"),
        ("bcp-calculator-13dimensions-v2", "13d"),
        ("BCP-CALCULATOR-13DIMENSIONS-V2", "13d"),
        ("simplified-v2", "simplified-v2"),
        ("bcp-simplified-v2", "simplified-v2"),
        ("bcp-calculator-simplified-v2", "simplified-v2"),
        ("simplified-v1", "simplified-v1"),
        ("simplified", "simplified-v1"),
        ("bcp-simplified", "simplified-v1"),
        ("bcp-calculator-simplified-v1", "simplified-v1"),
        ("independent", "independent"),
        ("bcp-independent", "independent"),
        ("independent-v1", "independent"),
        ("bcp-calculator-independent-v1", "independent"),
        ("fp-snap", "fp-snap"),
        ("SNAP", "fp-snap"),
        ("fp-snap-v1", "fp-snap"),
        ("bcp-calculator-snap-v1", "fp-snap"),
        ("  simplified-v2  ", "simplified-v2"),
    ],
)
def test_resolve_pipeline_aliases_and_canonical_ids_case_insensitive(
    monkeypatch: pytest.MonkeyPatch,
    raw_version: str,
    expected_version: str,
) -> None:
    monkeypatch.delenv("BCP_VERSION", raising=False)
    assert resolve_pipeline(raw_version).version == expected_version


def test_resolve_pipeline_invalid_raises_listing_all_supported_versions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("BCP_VERSION", raising=False)
    with pytest.raises(ValueError) as exc_info:
        resolve_pipeline("unknown-pipeline")

    message = str(exc_info.value)
    assert "unknown-pipeline" in message
    for version in SUPPORTED_VERSIONS:
        assert version in message


def test_list_pipelines_metadata() -> None:
    items = list_pipelines()
    assert [item["version"] for item in items] == list(SUPPORTED_VERSIONS)

    by_version: Dict[str, dict] = {item["version"]: item for item in items}

    assert by_version["13d"]["pipeline_id"] == "bcp-calculator-13dimensions-v2"
    assert by_version["13d"]["default_model"] == "gpt-6-luna"
    assert by_version["13d"]["validated_models"] == [
        "gpt-6-luna",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "amazon.nova-lite",
    ]
    assert by_version["13d"]["cell_count"] == 14
    assert by_version["13d"]["has_maturity"] is True

    assert by_version["simplified-v2"]["pipeline_id"] == "bcp-calculator-simplified-v2"
    assert by_version["simplified-v2"]["default_model"] == "mistral-small-2503"
    assert by_version["simplified-v2"]["validated_models"] == []
    assert by_version["simplified-v2"]["cell_count"] == 5
    assert by_version["simplified-v2"]["has_maturity"] is True

    assert by_version["simplified-v1"]["pipeline_id"] == "bcp-calculator-simplified-v1"
    assert by_version["simplified-v1"]["default_model"] == "gpt-4o-mini"
    assert by_version["simplified-v1"]["validated_models"] == []
    assert by_version["simplified-v1"]["cell_count"] == 6
    assert by_version["simplified-v1"]["has_maturity"] is True

    assert by_version["independent"]["pipeline_id"] == "bcp-calculator-independent-v1"
    assert by_version["independent"]["default_model"] == "gpt-4o-mini"
    assert by_version["independent"]["validated_models"] == []
    assert by_version["independent"]["cell_count"] == 6
    assert by_version["independent"]["has_maturity"] is True

    assert by_version["fp-snap"]["pipeline_id"] == "bcp-calculator-snap-v1"
    assert by_version["fp-snap"]["default_model"] == "gpt-4o-mini"
    assert by_version["fp-snap"]["validated_models"] == []
    assert by_version["fp-snap"]["cell_count"] == 2
    assert by_version["fp-snap"]["has_maturity"] is False

    for item in items:
        assert isinstance(item["name"], str) and item["name"]
        assert isinstance(item["description"], str) and item["description"]
        assert isinstance(item["aliases"], list) and item["aliases"]


def test_approved_models_property() -> None:
    assert PIPELINES["13d"].approved_models == (
        "gpt-6-luna",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "amazon.nova-lite",
    )
    assert PIPELINES["simplified-v2"].approved_models == ("mistral-small-2503",)
    assert PIPELINES["simplified-v1"].approved_models == ("gpt-4o-mini",)
    assert PIPELINES["independent"].approved_models == ("gpt-4o-mini",)
    assert PIPELINES["fp-snap"].approved_models == ("gpt-4o-mini",)


def test_binding_spec_upstream_cells() -> None:
    assert BindingSpec(alias="a", cell="c1").upstream_cells() == ("c1",)
    assert BindingSpec(alias="b", serialize_cells=("c1", "c2")).upstream_cells() == ("c1", "c2")
    assert BindingSpec(alias="c", static_value="N/A").upstream_cells() == ()


def test_independent_short_circuit_conditions() -> None:
    cells = {cell.name: cell for cell in PIPELINES["independent"].cells}

    for name, expected_score in (("business", 0), ("interface", 0), ("integration", 1)):
        binding = cells[name].bindings[0]
        assert binding.cell == "context_hints"
        assert binding.field == "isFunctional"
        assert binding.inject is False
        assert binding.condition is not None
        assert binding.condition.value is False
        assert binding.condition.result["score"] == expected_score
        assert binding.condition.result["items"] == []


def test_all_prompt_files_parse_with_jinja2() -> None:
    prompt_files = sorted(PROMPTS_DIR.rglob("*.md"))
    assert len(prompt_files) == 36

    env = Environment()
    for prompt_file in prompt_files:
        content = prompt_file.read_text(encoding="utf-8")
        env.parse(content)


def test_all_pipeline_prompts_and_override_render_with_strict_undefined() -> None:
    env = Environment(undefined=StrictUndefined)
    dummy_story = {
        "key": "FLWP-100",
        "summary": "Implement user profile screen",
        "description": "Users can edit their display name and save changes.",
    }

    for pipeline in PIPELINES.values():
        for cell in pipeline.cells:
            prompt_path = PROMPTS_DIR / cell.prompt
            assert prompt_path.is_file(), f"Missing prompt file: {prompt_path}"

            context: Dict[str, object] = {
                "story": dummy_story,
                "input": dummy_story,
            }
            for binding in cell.bindings:
                if binding.inject:
                    context[binding.alias] = (
                        binding.static_value if binding.static_value is not None else "1"
                    )

            rendered = env.from_string(prompt_path.read_text(encoding="utf-8")).render(**context)
            assert rendered.strip()

    override_path = PROMPTS_DIR / "thirteen/overrides/gpt-6-luna/functional/business-rules.md"
    assert override_path.is_file()
    rendered_override = env.from_string(override_path.read_text(encoding="utf-8")).render(
        story=dummy_story,
        input=dummy_story,
    )
    assert rendered_override.strip()


@pytest.mark.parametrize(
    ("version", "expected_cells", "expected_waves"),
    [
        ("13d", 14, 3),
        ("simplified-v2", 5, 2),
        ("simplified-v1", 6, 3),
        ("independent", 6, 3),
        ("fp-snap", 2, 1),
    ],
)
def test_pipeline_wave_dependency_graph(
    version: str,
    expected_cells: int,
    expected_waves: int,
) -> None:
    pipeline = PIPELINES[version]
    assert len(pipeline.cells) == expected_cells

    waves = _compute_waves(pipeline)
    assert len(waves) == expected_waves
    assert sum(len(wave) for wave in waves) == expected_cells
