import json
import logging

import pytest

from bcp.bcp_calculator import AGGREGATOR_FORMULA, FUNCTIONAL_DIMENSIONS, NFR_CELL, BCPCalculator
from bcp.logger import setup_logger


class FakePromptHandler:
    """Mock PromptHandler that returns canned responses keyed by prompt file path."""

    def __init__(self, responses):
        self._responses = responses
        self.calls = []

    def process_prompt(self, prompt_file, variables, bindings=None):
        self.calls.append(
            {"prompt_file": prompt_file, "variables": variables, "bindings": bindings}
        )
        return self._responses.get(prompt_file, {})


@pytest.fixture
def logger():
    return setup_logger(logging.DEBUG)


def _build_wave1_responses():
    """Return canned responses for all Wave 1 cells (10 functional + NFR)."""
    responses = {}
    for d in FUNCTIONAL_DIMENSIONS:
        responses[f"thirteen/functional/{d['prompt'].split('/')[-1]}"] = {
            "score": 5,
            "dimension": d["name"],
            "summary": f"Mocked {d['display']}",
        }
    responses["thirteen/nfr-scoring.md"] = {
        "score": 3,
        "dimension": "nfr_scoring",
        "dimension_quality_attributes": 1,
        "dimension_security_compliance": 1,
        "dimension_user_experience_accessibility": 1,
        "summary": "Mocked NFR",
    }
    return responses


def test_bcp_13d_happy_path(logger):
    """Test that the 13-dimensions pipeline produces correct total BCP."""
    responses = _build_wave1_responses()

    # Override specific cells with known values for predictable math
    responses["thirteen/functional/business-rules.md"] = {
        "summary": "2 rules found",
        "items": ["Rule 1 — Score: 3", "Rule 2 — Score: 5"],
        "scores_extracted": [3, 5],
    }
    responses["thirteen/functional/interface-elements.md"] = {
        "summary": "5 static, 5 dynamic",
        "context": "new",
        "static_elements": ["a", "b", "c", "d", "e"],
        "dynamic_elements": ["x", "y", "z", "w", "v"],
        "static_weight": 3,
        "dynamic_weight": 8,
    }
    responses["thirteen/functional/solution-variabilities.md"] = {
        "score": 3,
        "dimension_solution_variabilities": 3,
        "classification": "M",
    }
    responses["thirteen/functional/domain-entities.md"] = {
        "score": 2,
        "dimension_domain_entities": 2,
    }
    responses["thirteen/functional/new-domain-entities.md"] = {
        "score": 4,
        "block_a_modified": ["e1", "e2", "e3"],
        "block_b_new": [],
    }
    responses["thirteen/functional/roles-permissions.md"] = {
        "score": 3,
        "dimension_roles_permissions": 3,
    }
    responses["thirteen/functional/boundaries.md"] = {
        "summary": "2 boundaries",
        "items": ["Boundary 1 — Score: 2", "Boundary 2 — Score: 3"],
        "scores_extracted": [2, 3],
    }
    responses["thirteen/functional/background-processes.md"] = {
        "score": 5,
        "dimension_background_processes": 5,
    }
    responses["thirteen/functional/notifications.md"] = {
        "summary": "2 events",
        "notification_events": ["event1", "event2"],
    }
    responses["thirteen/functional/audits.md"] = {
        "summary": "1 entity",
        "audited_entities": [{"entity": "User"}],
    }
    responses["thirteen/nfr-scoring.md"] = {
        "score": 3,
        "dimension_quality_attributes": 1,
        "dimension_security_compliance": 1,
        "dimension_user_experience_accessibility": 1,
    }

    # Aggregator response (prompt is rendered with bindings, but output is LLM-generated)
    responses["thirteen/functional/aggregator.md"] = {
        "score": 0,  # will be overridden by formula
        "dimension": "aggregator",
        "dim_business_rules": 8,
        "dim_interface_elements": 11,
        "dim_solution_variabilities": 3,
        "dim_domain_entities": 2,
        "dim_new_domain_entities": 2,
        "dim_roles_permissions": 3,
        "dim_boundaries": 5,
        "dim_background_processes": 5,
        "dim_notifications": 2,
        "dim_audits": 1,
        "total_bcp_functional": 42,
    }

    # Maturity cells
    responses["thirteen/complexity-maturity.md"] = {
        "score": 3,
        "classification": "Meets Basic Standards",
    }
    responses["thirteen/invest-maturity.md"] = {
        "score": 4,
        "classification": "Demonstrates Good Maturity",
    }

    fake = FakePromptHandler(responses)
    calc = BCPCalculator(logger=logger, provider_name="openai", prompt_handler=fake)
    story = "Password Reset\nAs a user I want to reset my password."
    result = calc.calculate_bcp(story)

    # Verify breakdown has all 10 functional + NFR
    assert "business_rules" in result["breakdown"]
    assert "interface_elements" in result["breakdown"]
    assert "solution_variabilities" in result["breakdown"]
    assert "domain_entities" in result["breakdown"]
    assert "new_domain_entities" in result["breakdown"]
    assert "roles_permissions" in result["breakdown"]
    assert "boundaries" in result["breakdown"]
    assert "background_processes" in result["breakdown"]
    assert "notifications" in result["breakdown"]
    assert "audits" in result["breakdown"]
    assert "nfr" in result["breakdown"]

    # Verify individual dimension scores
    assert result["breakdown"]["business_rules"] == 8  # sum([3, 5])
    assert result["breakdown"]["interface_elements"] == 11  # ceil(5/5)*3 + ceil(5/5)*8 = 3+8
    assert result["breakdown"]["solution_variabilities"] == 3
    assert result["breakdown"]["domain_entities"] == 2
    assert result["breakdown"]["new_domain_entities"] == 2  # 2*ceil(3/3) + 5*ceil(0/3) = 2+0
    assert result["breakdown"]["roles_permissions"] == 3
    assert result["breakdown"]["boundaries"] == 5  # sum([2, 3])
    assert result["breakdown"]["background_processes"] == 5
    assert result["breakdown"]["notifications"] == 2  # count(2 events)
    assert result["breakdown"]["audits"] == 1  # count(1 entity)
    assert result["breakdown"]["nfr"] == 3  # 1+1+1

    # Total BCP = aggregator score + NFR score
    expected_aggregator = 8 + 11 + 3 + 2 + 2 + 3 + 5 + 5 + 2 + 1  # = 42
    assert result["total_bcp"] == expected_aggregator + 3  # 42 + 3 = 45

    # Verify maturity scores
    assert result["maturity"]["complexity"] == 3
    assert result["maturity"]["invest"] == 4

    # Verify all 14 cells are present
    assert len(result["cells"]) == 14


def test_bcp_13d_cell_failure_continues(logger):
    """Test that a failing functional cell doesn't halt the pipeline — it scores 0."""

    class ErrorPromptHandler(FakePromptHandler):
        def process_prompt(self, prompt_file, variables, bindings=None):
            if prompt_file == "thirteen/functional/business-rules.md":
                raise RuntimeError("LLM error")
            return super().process_prompt(prompt_file, variables, bindings)

    responses = _build_wave1_responses()
    responses["thirteen/functional/aggregator.md"] = {"score": 0, "dimension": "aggregator"}
    responses["thirteen/complexity-maturity.md"] = {"score": 2}
    responses["thirteen/invest-maturity.md"] = {"score": 2}

    fake = ErrorPromptHandler(responses)
    calc = BCPCalculator(logger=logger, provider_name="openai", prompt_handler=fake)
    story = "Test\nBody"
    result = calc.calculate_bcp(story)

    # business_rules cell should have score=0 due to error
    assert result["cells"]["functional_business_rules"]["score"] == 0
    assert "error" in result["cells"]["functional_business_rules"]["raw_output"]
    # Pipeline should continue — other cells should have scores
    assert result["total_bcp"] > 0


def test_bcp_13d_output_structure(logger):
    """Verify the output structure has all expected top-level keys."""
    responses = _build_wave1_responses()
    responses["thirteen/functional/aggregator.md"] = {"score": 0, "dimension": "aggregator"}
    responses["thirteen/complexity-maturity.md"] = {"score": 3}
    responses["thirteen/invest-maturity.md"] = {"score": 3}

    fake = FakePromptHandler(responses)
    calc = BCPCalculator(logger=logger, provider_name="openai", prompt_handler=fake)
    result = calc.calculate_bcp("My Story\nSome content")

    assert "story_name" in result
    assert "version" in result
    assert "pipeline_id" in result
    assert "model" in result
    assert "model_validated" in result
    assert "warnings" in result
    assert "cells" in result
    assert "breakdown" in result
    assert "maturity" in result
    assert "total_bcp" in result
    assert result["story_name"] == "My Story"
    assert result["version"] == "13d"
    assert result["pipeline_id"] == "bcp-calculator-13dimensions-v2"
    assert result["model_validated"] is True
    assert result["warnings"] == []


class FakeProviderMeta:
    def __init__(self, model_name: str, temperature: float = 0.0):
        self.model_name = model_name
        self.temperature = temperature


class FakePromptHandlerWithProvider(FakePromptHandler):
    def __init__(self, responses, model_name: str, temperature: float = 0.0):
        super().__init__(responses)
        self.provider = FakeProviderMeta(model_name=model_name, temperature=temperature)


def test_bcp_simplified_v2_happy_path_and_maturity_bindings(logger):
    responses = {
        "bcp-simplified-v2/business-rules.md": {"scores_extracted": [3, 5], "summary": "BR"},
        "bcp-simplified-v2/interface-elements.md": {
            "static_elements": ["a", "b"],
            "dynamic_elements": ["x"],
            "static_weight": 3,
            "dynamic_weight": 8,
            "summary": "IE",
        },
        "bcp-simplified-v2/boundaries.md": {"scores_extracted": [2, 3], "summary": "BN"},
        "bcp-simplified-v2/complexity-maturity.md": {"score": 4, "classification": "Good"},
        "bcp-simplified-v2/invest-maturity.md": {"score": 5, "classification": "Excellent"},
    }
    fake = FakePromptHandlerWithProvider(responses, model_name="mistral-small-2503")
    calc = BCPCalculator(
        logger=logger,
        provider_name="openai",
        prompt_handler=fake,
        version="simplified-v2",
    )
    result = calc.calculate_bcp("Checkout Story\nDetails")

    assert result["version"] == "simplified-v2"
    assert result["pipeline_id"] == "bcp-calculator-simplified-v2"
    assert result["model"] == "mistral-small-2503"
    assert result["model_validated"] is True
    assert result["warnings"] == []
    assert result["breakdown"] == {
        "business_rules": 8,
        "interface_elements": 11,
        "boundaries": 5,
    }
    assert result["total_bcp"] == 24
    assert result["maturity"] == {"complexity": 4, "invest": 5}
    assert len(result["cells"]) == 5

    maturity_call = next(
        c for c in fake.calls if c["prompt_file"] == "bcp-simplified-v2/complexity-maturity.md"
    )
    assert maturity_call["bindings"]["nfr_scoring"] == "N/A (not evaluated in BCP Simplified V2)"
    functional_payload = json.loads(maturity_call["bindings"]["functional_scoring"])
    assert set(functional_payload.keys()) == {"business_rules", "interface_elements", "boundaries"}


def test_bcp_simplified_v2_unapproved_model_emits_warning(logger, caplog):
    responses = {
        "bcp-simplified-v2/business-rules.md": {"scores_extracted": [2]},
        "bcp-simplified-v2/interface-elements.md": {
            "static_elements": [],
            "dynamic_elements": [],
            "static_weight": 3,
            "dynamic_weight": 8,
        },
        "bcp-simplified-v2/boundaries.md": {"scores_extracted": [1]},
        "bcp-simplified-v2/complexity-maturity.md": {"score": 3},
        "bcp-simplified-v2/invest-maturity.md": {"score": 3},
    }
    fake = FakePromptHandlerWithProvider(responses, model_name="claude-sonnet-4-6")
    calc = BCPCalculator(
        logger=logger,
        provider_name="claude",
        prompt_handler=fake,
        version="simplified-v2",
    )
    with caplog.at_level(logging.WARNING):
        result = calc.calculate_bcp("Checkout Story\nDetails")

    assert result["model"] == "claude-sonnet-4-6"
    assert result["model_validated"] is False
    assert len(result["warnings"]) == 1
    assert "mistral-small-2503" in result["warnings"][0]
    assert "high" in result["warnings"][0].lower()
    assert any("claude-sonnet-4-6" in record.message for record in caplog.records)


def test_bcp_simplified_v1_happy_path(logger):
    responses = {
        "bcp-simplified/break-elements.md": {
            "logicalRules": ["Rule A"],
            "interfaceElements": ["Button B"],
            "integrations": ["API C"],
        },
        "bcp-simplified/business.md": {"score": 5, "summary": "BR"},
        "bcp-simplified/interface.md": {"score": 3, "summary": "IE"},
        "bcp-simplified/integration.md": {"score": 8, "summary": "INT"},
        "bcp-simplified/complexity-maturity.md": {"score": 3},
        "bcp-simplified/invest-maturity.md": {"score": 4},
    }
    fake = FakePromptHandlerWithProvider(responses, model_name="gpt-4o-mini")
    calc = BCPCalculator(
        logger=logger,
        provider_name="openai",
        prompt_handler=fake,
        version="simplified-v1",
    )
    result = calc.calculate_bcp("Order Story\nBody")

    assert result["version"] == "simplified-v1"
    assert result["model_validated"] is True
    assert result["breakdown"] == {"business": 5, "interface": 3, "integration": 8}
    assert result["total_bcp"] == 16
    assert result["maturity"] == {"complexity": 3, "invest": 4}
    assert len(result["cells"]) == 6

    business_call = next(c for c in fake.calls if c["prompt_file"] == "bcp-simplified/business.md")
    assert json.loads(business_call["bindings"]["elements"]) == ["Rule A"]


def test_bcp_simplified_v1_support_failure_skips_wave2_llm_calls(logger):
    class SupportFailingHandler(FakePromptHandler):
        def process_prompt(self, prompt_file, variables, bindings=None):
            if prompt_file == "bcp-simplified/break-elements.md":
                raise RuntimeError("Upstream parser timeout")
            return super().process_prompt(prompt_file, variables, bindings)

    responses = {
        "bcp-simplified/complexity-maturity.md": {"score": 1},
        "bcp-simplified/invest-maturity.md": {"score": 1},
    }
    fake = SupportFailingHandler(responses)
    calc = BCPCalculator(
        logger=logger,
        provider_name="openai",
        prompt_handler=fake,
        version="simplified-v1",
    )
    result = calc.calculate_bcp("Order Story\nBody")

    called_prompts = {c["prompt_file"] for c in fake.calls}
    assert "bcp-simplified/business.md" not in called_prompts
    assert "bcp-simplified/interface.md" not in called_prompts
    assert "bcp-simplified/integration.md" not in called_prompts
    assert result["total_bcp"] == 0
    assert "error" in result["cells"]["business"]["raw_output"]
    assert "Upstream parser timeout" in result["cells"]["business"]["raw_output"]["error"]


def test_bcp_independent_short_circuit_when_non_functional(logger):
    responses = {
        "bcp-independent/context-hints.md": {"isFunctional": False, "summary": "Infra task"},
        "bcp-independent/complexity-maturity.md": {"score": 2},
        "bcp-independent/invest-maturity.md": {"score": 3},
    }
    fake = FakePromptHandlerWithProvider(responses, model_name="gpt-4o-mini")
    calc = BCPCalculator(
        logger=logger,
        provider_name="openai",
        prompt_handler=fake,
        version="independent",
    )
    result = calc.calculate_bcp("Upgrade PostgreSQL\nMigrate engine version.")

    called_prompts = {c["prompt_file"] for c in fake.calls}
    assert "bcp-independent/business.md" not in called_prompts
    assert "bcp-independent/interface.md" not in called_prompts
    assert "bcp-independent/integration.md" not in called_prompts
    assert result["breakdown"] == {"business": 0, "interface": 0, "integration": 1}
    assert result["total_bcp"] == 1
    assert result["maturity"] == {"complexity": 2, "invest": 3}


def test_bcp_independent_strict_boolean_does_not_short_circuit_on_zero(logger):
    responses = {
        "bcp-independent/context-hints.md": {"isFunctional": 0},
        "bcp-independent/business.md": {"score": 4},
        "bcp-independent/interface.md": {"score": 2},
        "bcp-independent/integration.md": {"score": 3},
        "bcp-independent/complexity-maturity.md": {"score": 3},
        "bcp-independent/invest-maturity.md": {"score": 4},
    }
    fake = FakePromptHandlerWithProvider(responses, model_name="gpt-4o-mini")
    calc = BCPCalculator(
        logger=logger,
        provider_name="openai",
        prompt_handler=fake,
        version="independent",
    )
    result = calc.calculate_bcp("Feature Story\nFunctional story.")

    called_prompts = {c["prompt_file"] for c in fake.calls}
    assert "bcp-independent/business.md" in called_prompts
    assert "bcp-independent/interface.md" in called_prompts
    assert "bcp-independent/integration.md" in called_prompts
    assert result["total_bcp"] == 9


def test_bcp_independent_functional_story_runs_all_cells(logger):
    responses = {
        "bcp-independent/context-hints.md": {"isFunctional": True},
        "bcp-independent/business.md": {"score": "5"},
        "bcp-independent/interface.md": {"score": 3},
        "bcp-independent/integration.md": {"score": 2},
        "bcp-independent/complexity-maturity.md": {"score": 4},
        "bcp-independent/invest-maturity.md": {"score": 4},
    }
    fake = FakePromptHandler(responses)
    calc = BCPCalculator(
        logger=logger,
        provider_name="openai",
        prompt_handler=fake,
        version="independent",
    )
    result = calc.calculate_bcp("Functional Story\nBody")

    assert result["total_bcp"] == 10
    assert result["breakdown"] == {"business": 5, "interface": 3, "integration": 2}


def test_bcp_fp_snap_happy_path_has_empty_maturity(logger):
    responses = {
        "fp-snap/fp-scoring.md": {
            "dimension_ilf": 7,
            "dimension_eif": 5,
            "dimension_ei": 3,
            "dimension_eo": 4,
            "dimension_eq": 3,
            "summary": "IFPUG summary",
        },
        "fp-snap/snap-scoring.md": {
            "dimension_data_operations": 2,
            "dimension_interface_design": 3,
            "dimension_technical_environment": 1,
            "dimension_architecture": 4,
            "summary": "SNAP summary",
        },
    }
    fake = FakePromptHandlerWithProvider(responses, model_name="gpt-4o-mini")
    calc = BCPCalculator(
        logger=logger,
        provider_name="openai",
        prompt_handler=fake,
        version="fp-snap",
    )
    result = calc.calculate_bcp("Data Export\nExport CSV")

    assert result["version"] == "fp-snap"
    assert result["pipeline_id"] == "bcp-calculator-snap-v1"
    assert result["breakdown"] == {"fp_scoring": 22, "snap_scoring": 10}
    assert result["total_bcp"] == 32
    assert result["maturity"] == {}
    assert len(result["cells"]) == 2
    assert result["cells"]["fp_scoring"]["raw_output"]["dimension_ilf"] == 7


def test_bcp_calculator_rejects_cyclic_pipeline(logger):
    from bcp.pipelines import BindingSpec, CellSpec, PipelineSpec

    cyclic = PipelineSpec(
        version="cyclic-test",
        pipeline_id="cyclic-test-v1",
        name="Cyclic",
        description="Invalid cyclic pipeline",
        aliases=("cyclic-test",),
        cells=(
            CellSpec(
                name="cell_a",
                display_name="A",
                role="SCORING",
                prompt="fp-snap/fp-scoring.md",
                bindings=(BindingSpec(alias="b", cell="cell_b"),),
            ),
            CellSpec(
                name="cell_b",
                display_name="B",
                role="SCORING",
                prompt="fp-snap/snap-scoring.md",
                bindings=(BindingSpec(alias="a", cell="cell_a"),),
            ),
        ),
        score_formula="cell_a.score + cell_b.score",
        default_model="gpt-4o-mini",
    )
    fake = FakePromptHandler({})
    calc = BCPCalculator(logger=logger, provider_name="openai", prompt_handler=fake)
    with pytest.raises(RuntimeError, match="Cyclic or unresolved cell dependencies"):
        calc.calculate_bcp("Story\nBody", pipeline=cyclic)


def test_bcp_calculator_fail_fast_on_invalid_version(logger):
    with pytest.raises(ValueError, match="Unsupported BCP version"):
        BCPCalculator(logger=logger, provider_name="openai", version="non-existent")


def test_bcp_13d_unapproved_model_and_nonzero_temperature_warnings(logger):
    responses = _build_wave1_responses()
    responses["thirteen/functional/aggregator.md"] = {"score": 0}
    responses["thirteen/complexity-maturity.md"] = {"score": 3}
    responses["thirteen/invest-maturity.md"] = {"score": 3}

    fake = FakePromptHandlerWithProvider(
        responses,
        model_name="openai.gpt-5.6-luna",
        temperature=0.7,
    )
    calc = BCPCalculator(logger=logger, provider_name="bedrock", prompt_handler=fake)
    result = calc.calculate_bcp("Story\nBody")

    assert result["model"] == "openai.gpt-5.6-luna"
    assert result["model_validated"] is False
    assert len(result["warnings"]) == 2
    assert any("gpt-6-luna" in w and "amazon.nova-lite" in w for w in result["warnings"])
    assert any("temperature=0.7" in w for w in result["warnings"])


def test_bcp_calculator_runtime_version_override_and_formula_fallback_zero(logger):
    responses = {
        "fp-snap/fp-scoring.md": {"summary": "missing all dimension fields and score"},
        "fp-snap/snap-scoring.md": {
            "dimension_data_operations": 1,
            "dimension_interface_design": 1,
            "dimension_technical_environment": 1,
            "dimension_architecture": 1,
        },
    }
    fake = FakePromptHandler(responses)
    calc = BCPCalculator(logger=logger, provider_name="openai", prompt_handler=fake)
    result = calc.calculate_bcp("Story\nBody", version="fp-snap")

    assert result["version"] == "fp-snap"
    assert result["breakdown"]["fp_scoring"] == 0
    assert result["breakdown"]["snap_scoring"] == 4
    assert result["total_bcp"] == 4


def test_bcp_calculator_helper_edge_cases():
    from bcp.bcp_calculator import _coerce_score_value, _matches_when_condition
    from bcp.pipelines import BindingSpec, CellSpec, WhenCondition

    assert _coerce_score_value(True) == 0
    assert _coerce_score_value(None) == 0
    assert _coerce_score_value("   ") == 0
    assert _coerce_score_value("not-a-number") == 0
    assert _coerce_score_value("nan") == 0
    assert _coerce_score_value(float("inf")) == 0
    assert _coerce_score_value("3.5") == 3.5
    assert _coerce_score_value([1, 2]) == 0

    assert _matches_when_condition(True, False) is False
    assert _matches_when_condition(True, 1) is False
    assert _matches_when_condition(5, 5) is True
    assert _matches_when_condition("a", "b") is False

    completed = {"src": {"score": 0, "raw_output": {"flag": "skip"}}}
    cell_score = CellSpec(
        name="dst1",
        display_name="Dst1",
        role="SCORING",
        prompt="fp-snap/fp-scoring.md",
        bindings=(
            BindingSpec(
                alias="s",
                cell="src",
                field="score",
                condition=WhenCondition(value=0, result={"score": 2}),
            ),
        ),
    )
    matched_score = BCPCalculator._evaluate_when_conditions(cell_score, completed)
    assert matched_score is not None and matched_score["score"] == 2

    cell_raw = CellSpec(
        name="dst2",
        display_name="Dst2",
        role="SCORING",
        prompt="fp-snap/fp-scoring.md",
        bindings=(
            BindingSpec(
                alias="r",
                cell="src",
                field=None,
                condition=WhenCondition(value={"flag": "skip"}, result={"score": 3}),
            ),
        ),
    )
    matched_raw = BCPCalculator._evaluate_when_conditions(cell_raw, completed)
    assert matched_raw is not None and matched_raw["score"] == 3

    assert BCPCalculator._extract_binding_value(BindingSpec(alias="empty"), completed) == ""
