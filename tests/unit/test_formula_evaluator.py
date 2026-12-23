import logging
from typing import Any, Dict

import pytest

from bcp.formula_evaluator import FormulaEvaluator
from bcp.logger import setup_logger
from bcp.pipelines import PIPELINES


@pytest.fixture
def evaluator() -> FormulaEvaluator:
    logger = setup_logger(logging.DEBUG)
    return FormulaEvaluator(logger)


def test_sum_scores_extracted(evaluator: FormulaEvaluator) -> None:
    output = {"scores_extracted": [1, 3, 2, 8]}
    assert evaluator.evaluate("sum(scores_extracted)", output) == 14


def test_sum_empty_array(evaluator: FormulaEvaluator) -> None:
    output: Dict[str, Any] = {"scores_extracted": []}
    assert evaluator.evaluate("sum(scores_extracted)", output) == 0


def test_sum_single_element(evaluator: FormulaEvaluator) -> None:
    output = {"scores_extracted": [5]}
    assert evaluator.evaluate("sum(scores_extracted)", output) == 5


def test_sum_missing_field(evaluator: FormulaEvaluator) -> None:
    assert evaluator.evaluate("sum(scores_extracted)", {}) == 0


def test_sum_none_field(evaluator: FormulaEvaluator) -> None:
    assert evaluator.evaluate("sum(scores_extracted)", {"scores_extracted": None}) == 0


def test_sum_coerces_numeric_string_elements(evaluator: FormulaEvaluator) -> None:
    output = {"scores_extracted": [1, "3", "2.5"]}
    assert evaluator.evaluate("sum(scores_extracted)", output) == 6.5


def test_sum_rejects_boolean_element(evaluator: FormulaEvaluator) -> None:
    with pytest.raises(ValueError):
        evaluator.evaluate("sum(scores_extracted)", {"scores_extracted": [1, True, 2]})

    with pytest.raises(ValueError):
        evaluator.evaluate("sum(scores_extracted)", {"scores_extracted": [False]})


def test_sum_rejects_boolean_scalar(evaluator: FormulaEvaluator) -> None:
    with pytest.raises(ValueError):
        evaluator.evaluate("sum(scores_extracted)", {"scores_extracted": True})


def test_count_notification_events(evaluator: FormulaEvaluator) -> None:
    output = {"notification_events": ["event1", "event2", "event3"]}
    assert evaluator.evaluate("count(notification_events)", output) == 3


def test_count_empty_array(evaluator: FormulaEvaluator) -> None:
    output: Dict[str, Any] = {"notification_events": []}
    assert evaluator.evaluate("count(notification_events)", output) == 0


def test_count_audited_entities(evaluator: FormulaEvaluator) -> None:
    output = {"audited_entities": [{"entity": "User"}, {"entity": "Order"}]}
    assert evaluator.evaluate("count(audited_entities)", output) == 2


def test_count_missing_field(evaluator: FormulaEvaluator) -> None:
    assert evaluator.evaluate("count(notification_events)", {}) == 0


def test_count_none_field(evaluator: FormulaEvaluator) -> None:
    assert evaluator.evaluate("count(notification_events)", {"notification_events": None}) == 0


def test_count_rejects_boolean_scalar(evaluator: FormulaEvaluator) -> None:
    with pytest.raises(ValueError):
        evaluator.evaluate("count(notification_events)", {"notification_events": False})


def test_dimension_direct_value(evaluator: FormulaEvaluator) -> None:
    output = {"dimension_solution_variabilities": 3}
    assert evaluator.evaluate("dimension_solution_variabilities", output) == 3


def test_dimension_zero(evaluator: FormulaEvaluator) -> None:
    output = {"dimension_roles_permissions": 0}
    assert evaluator.evaluate("dimension_roles_permissions", output) == 0


def test_dimension_missing_raises_value_error(evaluator: FormulaEvaluator) -> None:
    with pytest.raises(ValueError):
        evaluator.evaluate("dimension_domain_entities", {})

    with pytest.raises(ValueError):
        evaluator.evaluate("unknown_cell.score", {})


def test_numeric_string_coercion(evaluator: FormulaEvaluator) -> None:
    assert evaluator.evaluate("dimension_domain_entities", {"dimension_domain_entities": "9"}) == 9
    assert (
        evaluator.evaluate("dimension_domain_entities", {"dimension_domain_entities": "3.5"}) == 3.5
    )
    assert (
        evaluator.evaluate("dimension_domain_entities", {"dimension_domain_entities": " 4.0 "}) == 4
    )

    with pytest.raises(ValueError):
        evaluator.evaluate("dimension_domain_entities", {"dimension_domain_entities": "not-a-num"})

    with pytest.raises(ValueError):
        evaluator.evaluate("dimension_domain_entities", {"dimension_domain_entities": "nan"})


def test_boolean_rejected_in_field_and_binding(evaluator: FormulaEvaluator) -> None:
    with pytest.raises(ValueError):
        evaluator.evaluate("dimension_domain_entities", {"dimension_domain_entities": True})

    with pytest.raises(ValueError):
        evaluator.evaluate("dimension_domain_entities", {"dimension_domain_entities": False})

    with pytest.raises(ValueError):
        evaluator.evaluate("dim_audits", {}, bindings={"dim_audits": True})

    with pytest.raises(ValueError):
        evaluator.evaluate("cell_a.score", {}, bindings={"cell_a": {"score": False}})


def test_dotted_identifiers_flat_and_nested(evaluator: FormulaEvaluator) -> None:
    flat_bindings = {"functional_aggregator.score": 12, "nfr_scoring.score": 5}
    assert (
        evaluator.evaluate(
            "functional_aggregator.score + nfr_scoring.score",
            {},
            bindings=flat_bindings,
        )
        == 17
    )

    nested_bindings = {
        "functional_aggregator": {"score": 12},
        "nfr_scoring": {"score": 5},
    }
    assert (
        evaluator.evaluate(
            "functional_aggregator.score + nfr_scoring.score",
            {},
            bindings=nested_bindings,
        )
        == 17
    )

    nested_output = {"fp_scoring": {"score": "8"}, "snap_scoring": {"score": "4.5"}}
    assert evaluator.evaluate("fp_scoring.score + snap_scoring.score", nested_output) == 12.5


def test_dotted_identifier_prefix_ordering(evaluator: FormulaEvaluator) -> None:
    bindings = {"cell.score": 10, "cell": 2}
    assert evaluator.evaluate("cell.score + cell", {}, bindings=bindings) == 12


def test_interface_elements_new_context(evaluator: FormulaEvaluator) -> None:
    output = {
        "static_elements": ["a", "b", "c", "d", "e"],
        "dynamic_elements": ["x", "y", "z", "w", "v"],
        "static_weight": 3,
        "dynamic_weight": 8,
    }
    formula = (
        "ceil(count(static_elements)/5)*static_weight + "
        "ceil(count(dynamic_elements)/5)*dynamic_weight"
    )
    assert evaluator.evaluate(formula, output) == 11


def test_interface_elements_existing_context(evaluator: FormulaEvaluator) -> None:
    output = {
        "static_elements": ["a", "b"],
        "dynamic_elements": ["x"],
        "static_weight": 2,
        "dynamic_weight": 5,
    }
    formula = (
        "ceil(count(static_elements)/5)*static_weight + "
        "ceil(count(dynamic_elements)/5)*dynamic_weight"
    )
    assert evaluator.evaluate(formula, output) == 7


def test_interface_elements_empty(evaluator: FormulaEvaluator) -> None:
    output = {
        "static_elements": [],
        "dynamic_elements": [],
        "static_weight": 3,
        "dynamic_weight": 8,
    }
    formula = (
        "ceil(count(static_elements)/5)*static_weight + "
        "ceil(count(dynamic_elements)/5)*dynamic_weight"
    )
    assert evaluator.evaluate(formula, output) == 0


def test_interface_elements_large_count(evaluator: FormulaEvaluator) -> None:
    output = {
        "static_elements": ["a"] * 12,
        "dynamic_elements": ["x"] * 7,
        "static_weight": 3,
        "dynamic_weight": 8,
    }
    formula = (
        "ceil(count(static_elements)/5)*static_weight + "
        "ceil(count(dynamic_elements)/5)*dynamic_weight"
    )
    assert evaluator.evaluate(formula, output) == 25


def test_new_domain_entities_block_a_only(evaluator: FormulaEvaluator) -> None:
    output = {
        "block_a_modified": ["e1", "e2", "e3"],
        "block_b_new": [],
    }
    assert (
        evaluator.evaluate(
            "2*ceil(count(block_a_modified)/3) + 5*ceil(count(block_b_new)/3)",
            output,
        )
        == 2
    )


def test_new_domain_entities_both_blocks(evaluator: FormulaEvaluator) -> None:
    output = {
        "block_a_modified": ["e1", "e2", "e3", "e4", "e5"],
        "block_b_new": ["e6", "e7", "e8"],
    }
    assert (
        evaluator.evaluate(
            "2*ceil(count(block_a_modified)/3) + 5*ceil(count(block_b_new)/3)",
            output,
        )
        == 9
    )


def test_new_domain_entities_empty(evaluator: FormulaEvaluator) -> None:
    output: Dict[str, Any] = {
        "block_a_modified": [],
        "block_b_new": [],
    }
    assert (
        evaluator.evaluate(
            "2*ceil(count(block_a_modified)/3) + 5*ceil(count(block_b_new)/3)",
            output,
        )
        == 0
    )


def test_aggregator_sum_of_bindings(evaluator: FormulaEvaluator) -> None:
    bindings = {
        "dim_business_rules": 8,
        "dim_interface_elements": 11,
        "dim_solution_variabilities": 3,
        "dim_domain_entities": 2,
        "dim_new_domain_entities": 4,
        "dim_roles_permissions": 3,
        "dim_boundaries": 5,
        "dim_background_processes": 5,
        "dim_notifications": 2,
        "dim_audits": 1,
    }
    formula = (
        "dim_business_rules + dim_interface_elements + dim_solution_variabilities + "
        "dim_domain_entities + dim_new_domain_entities + dim_roles_permissions + "
        "dim_boundaries + dim_background_processes + dim_notifications + dim_audits"
    )
    assert evaluator.evaluate(formula, output={}, bindings=bindings) == 44


def test_aggregator_with_zero_bindings(evaluator: FormulaEvaluator) -> None:
    bindings = {
        f"dim_{dim}": 0
        for dim in (
            "business_rules",
            "interface_elements",
            "solution_variabilities",
            "domain_entities",
            "new_domain_entities",
            "roles_permissions",
            "boundaries",
            "background_processes",
            "notifications",
            "audits",
        )
    }
    formula = (
        "dim_business_rules + dim_interface_elements + dim_solution_variabilities + "
        "dim_domain_entities + dim_new_domain_entities + dim_roles_permissions + "
        "dim_boundaries + dim_background_processes + dim_notifications + dim_audits"
    )
    assert evaluator.evaluate(formula, output={}, bindings=bindings) == 0


def test_nfr_sum(evaluator: FormulaEvaluator) -> None:
    output = {
        "dimension_quality_attributes": 3,
        "dimension_security_compliance": 5,
        "dimension_user_experience_accessibility": 1,
    }
    formula = (
        "dimension_quality_attributes + dimension_security_compliance + "
        "dimension_user_experience_accessibility"
    )
    assert evaluator.evaluate(formula, output) == 9


def test_nfr_all_zero(evaluator: FormulaEvaluator) -> None:
    output = {
        "dimension_quality_attributes": 0,
        "dimension_security_compliance": 0,
        "dimension_user_experience_accessibility": 0,
    }
    formula = (
        "dimension_quality_attributes + dimension_security_compliance + "
        "dimension_user_experience_accessibility"
    )
    assert evaluator.evaluate(formula, output) == 0


def test_unary_plus_and_minus(evaluator: FormulaEvaluator) -> None:
    assert evaluator.evaluate("-x + +y", {"x": 3, "y": 10}) == 7
    assert evaluator.evaluate("10 - x", {"x": -4}) == 14


@pytest.mark.parametrize("expr", ["2 ** 3", "10 // 3", "10 % 3"])
def test_disallowed_binary_operators_raise(evaluator: FormulaEvaluator, expr: str) -> None:
    with pytest.raises(ValueError):
        evaluator.evaluate(expr, {})


def test_division_by_zero_raises(evaluator: FormulaEvaluator) -> None:
    with pytest.raises(ValueError):
        evaluator.evaluate("10 / 0", {})

    with pytest.raises(ValueError):
        evaluator.evaluate("a / b", {"a": 10, "b": 0})


def test_syntax_and_ast_safety_errors_raise(evaluator: FormulaEvaluator) -> None:
    with pytest.raises(ValueError):
        evaluator.evaluate("1 + * 2", {})

    with pytest.raises(ValueError):
        evaluator.evaluate("'hello'", {})

    with pytest.raises(ValueError):
        evaluator.evaluate("~5", {})

    with pytest.raises(ValueError):
        evaluator.evaluate("ceil(1, 2)", {})

    with pytest.raises(ValueError):
        evaluator.evaluate("1 < 2", {})

    with pytest.raises(ValueError):
        evaluator.evaluate("1e308 * 10", {})

    with pytest.raises(ValueError):
        FormulaEvaluator._safe_eval("True")


def test_coercion_edge_cases(evaluator: FormulaEvaluator) -> None:
    assert evaluator.evaluate("sum(scores_extracted)", {"scores_extracted": 7}) == 7
    assert evaluator.evaluate("count(notification_events)", {"notification_events": 4}) == 4

    with pytest.raises(ValueError):
        evaluator.evaluate("x", {"x": float("inf")})

    with pytest.raises(ValueError):
        evaluator.evaluate("x", {"x": "   "})

    with pytest.raises(ValueError):
        evaluator.evaluate("x", {"x": [1, 2]})


def test_empty_formula_raises(evaluator: FormulaEvaluator) -> None:
    with pytest.raises(ValueError):
        evaluator.evaluate("", {})


def test_invalid_formula_raises(evaluator: FormulaEvaluator) -> None:
    with pytest.raises(ValueError):
        evaluator.evaluate("invalid_func(123)", {"invalid_func": 1})


def test_formula_with_none_value(evaluator: FormulaEvaluator) -> None:
    output = {"dimension_solution_variabilities": None}
    assert evaluator.evaluate("dimension_solution_variabilities", output) == 0


def test_all_five_pipeline_formulas(evaluator: FormulaEvaluator) -> None:
    thirteen_total = PIPELINES["13d"].score_formula
    assert (
        evaluator.evaluate(
            thirteen_total,
            {},
            bindings={"functional_aggregator": {"score": 30}, "nfr_scoring": {"score": 7}},
        )
        == 37
    )

    simplified_v2_total = PIPELINES["simplified-v2"].score_formula
    assert (
        evaluator.evaluate(
            simplified_v2_total,
            {},
            bindings={
                "business_rules": {"score": 6},
                "interface_elements": {"score": 11},
                "boundaries": {"score": 4},
            },
        )
        == 21
    )

    simplified_v1_total = PIPELINES["simplified-v1"].score_formula
    assert (
        evaluator.evaluate(
            simplified_v1_total,
            {},
            bindings={
                "business": {"score": 5},
                "interface": {"score": 3},
                "integration": {"score": 2},
            },
        )
        == 10
    )

    independent_total = PIPELINES["independent"].score_formula
    assert (
        evaluator.evaluate(
            independent_total,
            {},
            bindings={
                "business": {"score": 0},
                "interface": {"score": 0},
                "integration": {"score": 1},
            },
        )
        == 1
    )

    fp_snap_cells = {cell.name: cell for cell in PIPELINES["fp-snap"].cells}
    fp_formula = fp_snap_cells["fp_scoring"].score_formula
    snap_formula = fp_snap_cells["snap_scoring"].score_formula
    assert fp_formula is not None
    assert snap_formula is not None

    fp_score = evaluator.evaluate(
        fp_formula,
        {
            "dimension_ilf": 7,
            "dimension_eif": 5,
            "dimension_ei": 3,
            "dimension_eo": 4,
            "dimension_eq": 3,
        },
    )
    snap_score = evaluator.evaluate(
        snap_formula,
        {
            "dimension_data_operations": 6,
            "dimension_interface_design": 4,
            "dimension_technical_environment": 2,
            "dimension_architecture": 3,
        },
    )
    assert fp_score == 22
    assert snap_score == 15
    assert (
        evaluator.evaluate(
            PIPELINES["fp-snap"].score_formula,
            {},
            bindings={
                "fp_scoring": {"score": fp_score},
                "snap_scoring": {"score": snap_score},
            },
        )
        == 37
    )
