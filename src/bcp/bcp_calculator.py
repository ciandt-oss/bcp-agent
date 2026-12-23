"""Multi-version wave-based orchestrator for BCP calculation pipelines."""

import copy
import json
import logging
import math
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Optional, Union

from .formula_evaluator import FormulaEvaluator
from .logger import StepLogger
from .model_utils import validate_model_governance
from .pipelines import (
    PIPELINES,
    BindingSpec,
    CellSpec,
    PipelineSpec,
    resolve_pipeline,
)
from .prompt_handler import PromptHandler

FUNCTIONAL_DIMENSIONS: List[Dict[str, str]] = [
    {
        "name": cell.breakdown_key or cell.name,
        "display": cell.display_name,
        "prompt": cell.prompt,
        "formula": cell.score_formula or "",
    }
    for cell in PIPELINES["13d"].cells
    if cell.name.startswith("functional_") and cell.name != "functional_aggregator"
]

NFR_CELL: Dict[str, str] = {
    "name": "nfr_scoring",
    "display": "NFR BCP (3 dimensions)",
    "prompt": "thirteen/nfr-scoring.md",
    "formula": (
        "dimension_quality_attributes + dimension_security_compliance + "
        "dimension_user_experience_accessibility"
    ),
}

AGGREGATOR_CELL: Dict[str, str] = {
    "name": "functional_aggregator",
    "display": "Functional Aggregator",
    "prompt": "thirteen/functional/aggregator.md",
}

MATURITY_CELLS: List[Dict[str, str]] = [
    {
        "name": "complexity_maturity",
        "display": "Complexity Maturity",
        "prompt": "thirteen/complexity-maturity.md",
    },
    {
        "name": "invest_maturity",
        "display": "INVEST Maturity",
        "prompt": "thirteen/invest-maturity.md",
    },
]

AGGREGATOR_FORMULA: str = " + ".join(f"dim_{d['name']}" for d in FUNCTIONAL_DIMENSIONS)

Number = Union[int, float]


def _coerce_score_value(value: Any) -> Number:
    if isinstance(value, bool) or value is None:
        return 0
    if isinstance(value, (int, float)):
        return value if math.isfinite(value) else 0
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return 0
        try:
            parsed = float(stripped)
        except ValueError:
            return 0
        if not math.isfinite(parsed):
            return 0
        return int(parsed) if parsed.is_integer() else parsed
    return 0


def _matches_when_condition(actual: Any, expected: Any) -> bool:
    if isinstance(expected, bool):
        return isinstance(actual, bool) and actual is expected
    if isinstance(actual, bool):
        return False
    return bool(actual == expected)


class BCPCalculator:
    """Declarative wave-based calculator supporting all five BCP pipeline versions."""

    def __init__(
        self,
        logger: logging.Logger,
        provider_name: str = "openai",
        prompt_handler: Optional[PromptHandler] = None,
        max_workers: int = 5,
        version: Optional[str] = None,
        model_name: Optional[str] = None,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        flow_tenant: Optional[str] = None,
        flow_agent: Optional[str] = None,
        region: Optional[str] = None,
    ) -> None:
        """Initialize the BCP calculator and fail fast on invalid pipeline version."""
        self.logger = logger
        self.provider_name = provider_name
        self.version = version
        self.model_name = model_name
        self.pipeline = resolve_pipeline(version)
        self.prompt_handler = prompt_handler or PromptHandler(
            logger,
            provider_name=provider_name,
            model_name=model_name,
            api_key=api_key,
            base_url=base_url,
            flow_tenant=flow_tenant,
            flow_agent=flow_agent,
            region=region,
        )
        self.formula_evaluator = FormulaEvaluator(logger)
        self.max_workers = max(1, max_workers)

    def calculate_bcp(
        self,
        story_content: str,
        version: Optional[str] = None,
        pipeline: Optional[PipelineSpec] = None,
    ) -> Dict[str, Any]:
        """Execute all waves of the active BCP pipeline and return structured results."""
        if pipeline is not None:
            active_pipeline = pipeline
        elif version is not None:
            active_pipeline = resolve_pipeline(version)
        elif self.version is not None:
            active_pipeline = resolve_pipeline(self.version)
        else:
            active_pipeline = resolve_pipeline(None)

        self.logger.info(
            f"Starting BCP calculation (version={active_pipeline.version}, "
            f"pipeline_id={active_pipeline.pipeline_id})"
        )

        active_model, active_temperature = self._inspect_provider_model()
        model_validated, warnings = validate_model_governance(
            model_name=active_model,
            approved_models=active_pipeline.approved_models,
            pipeline_version=active_pipeline.version,
            pipeline_id=active_pipeline.pipeline_id,
            temperature=active_temperature,
            is_multi_model_validated=bool(active_pipeline.validated_models),
        )
        for warning_message in warnings:
            self.logger.warning(warning_message)

        story_vars = PromptHandler.prepare_story_variables(story_content)
        story_name = str(story_vars["story"]["summary"])

        completed_cells = self._execute_pipeline_waves(active_pipeline, story_vars)
        ordered_cells: Dict[str, Dict[str, Any]] = {
            cell.name: completed_cells[cell.name] for cell in active_pipeline.cells
        }

        breakdown: Dict[str, Number] = {
            cell.breakdown_key: ordered_cells[cell.name].get("score", 0)
            for cell in active_pipeline.cells
            if cell.breakdown_key
        }
        maturity: Dict[str, Number] = {
            cell.maturity_key: ordered_cells[cell.name].get("score", 0)
            for cell in active_pipeline.cells
            if cell.maturity_key
        }

        total_bindings: Dict[str, Any] = {
            f"{name}.score": cell_result.get("score", 0)
            for name, cell_result in ordered_cells.items()
        }
        total_bcp = self.formula_evaluator.evaluate(
            formula=active_pipeline.score_formula,
            output={},
            bindings=total_bindings,
        )

        results: Dict[str, Any] = {
            "story_name": story_name,
            "version": active_pipeline.version,
            "pipeline_id": active_pipeline.pipeline_id,
            "model": active_model,
            "model_validated": model_validated,
            "warnings": warnings,
            "cells": ordered_cells,
            "breakdown": breakdown,
            "maturity": maturity,
            "total_bcp": total_bcp,
        }

        self.logger.info(
            f"BCP calculation completed (version={active_pipeline.version}, "
            f"total_bcp={total_bcp}, model_validated={model_validated})"
        )
        return results

    def _inspect_provider_model(self) -> tuple[str, Optional[float]]:
        provider = getattr(self.prompt_handler, "provider", None)
        if provider is None:
            return ("", None)
        model_name = getattr(provider, "model_name", None) or getattr(provider, "model", None) or ""
        raw_temp = getattr(provider, "temperature", 0.0)
        temperature: Optional[float] = (
            float(raw_temp)
            if isinstance(raw_temp, (int, float)) and not isinstance(raw_temp, bool)
            else None
        )
        return (str(model_name), temperature)

    def _execute_pipeline_waves(
        self,
        pipeline: PipelineSpec,
        story_vars: Dict[str, Any],
    ) -> Dict[str, Dict[str, Any]]:
        completed: Dict[str, Dict[str, Any]] = {}
        cell_roles: Dict[str, str] = {cell.name: cell.role for cell in pipeline.cells}
        pending: List[CellSpec] = list(pipeline.cells)
        wave_index = 0

        while pending:
            wave_index += 1
            ready = [
                cell
                for cell in pending
                if all(
                    dep in completed
                    for binding in cell.bindings
                    for dep in binding.upstream_cells()
                )
            ]
            if not ready:
                unresolved = ", ".join(cell.name for cell in pending)
                raise RuntimeError(
                    f"Cyclic or unresolved cell dependencies in pipeline '{pipeline.version}': "
                    f"{unresolved}"
                )

            ready_names = {cell.name for cell in ready}
            pending = [cell for cell in pending if cell.name not in ready_names]

            wave_name = f"Wave {wave_index}"
            wave_results = self._execute_wave(
                cells=ready,
                story_vars=story_vars,
                completed=completed,
                cell_roles=cell_roles,
                wave_name=wave_name,
            )
            completed.update(wave_results)

        return completed

    def _execute_wave(
        self,
        cells: List[CellSpec],
        story_vars: Dict[str, Any],
        completed: Dict[str, Dict[str, Any]],
        cell_roles: Dict[str, str],
        wave_name: str,
    ) -> Dict[str, Dict[str, Any]]:
        self.logger.info(f"{wave_name}: executing {len(cells)} cell(s) in parallel")
        wave_results: Dict[str, Dict[str, Any]] = {}

        if len(cells) == 1:
            cell = cells[0]
            try:
                wave_results[cell.name] = self._execute_cell(
                    cell=cell,
                    story_vars=story_vars,
                    completed=completed,
                    cell_roles=cell_roles,
                )
            except Exception as exc:
                self.logger.error(f"{wave_name} — cell '{cell.name}' failed: {exc}")
                wave_results[cell.name] = {"score": 0, "raw_output": {"error": str(exc)}}
            return wave_results

        worker_count = min(self.max_workers, len(cells))
        with ThreadPoolExecutor(max_workers=worker_count) as executor:
            futures = {
                executor.submit(
                    self._execute_cell,
                    cell,
                    story_vars,
                    completed,
                    cell_roles,
                ): cell.name
                for cell in cells
            }

            for future in as_completed(futures):
                cell_name = futures[future]
                try:
                    result = future.result()
                    wave_results[cell_name] = result
                    StepLogger(self.logger, cell_name).info(
                        f"Completed with score: {result.get('score', 'N/A')}"
                    )
                except Exception as exc:
                    self.logger.error(f"{wave_name} — cell '{cell_name}' failed: {exc}")
                    wave_results[cell_name] = {"score": 0, "raw_output": {"error": str(exc)}}

        return wave_results

    def _execute_cell(
        self,
        cell: CellSpec,
        story_vars: Dict[str, Any],
        completed: Dict[str, Dict[str, Any]],
        cell_roles: Dict[str, str],
    ) -> Dict[str, Any]:
        step_logger = StepLogger(self.logger, cell.name)
        step_logger.info(f"Processing cell: {cell.display_name}")

        upstream_error = self._find_support_failure(cell, completed, cell_roles)
        if upstream_error is not None:
            step_logger.warning(upstream_error)
            return {"score": 0, "raw_output": {"error": upstream_error}}

        short_circuit = self._evaluate_when_conditions(cell, completed)
        if short_circuit is not None:
            step_logger.info(f"Short-circuit matched. Score: {short_circuit['score']}")
            return short_circuit

        prompt_bindings, formula_bindings = self._resolve_cell_bindings(cell, completed)

        raw_output = self.prompt_handler.process_prompt(
            prompt_file=cell.prompt,
            variables=story_vars,
            bindings=prompt_bindings if prompt_bindings else None,
        )

        score = self._compute_cell_score(cell, raw_output, formula_bindings, step_logger)
        step_logger.info(f"Cell completed. Score: {score}")
        return {"score": score, "raw_output": raw_output}

    @staticmethod
    def _find_support_failure(
        cell: CellSpec,
        completed: Dict[str, Dict[str, Any]],
        cell_roles: Dict[str, str],
    ) -> Optional[str]:
        for binding in cell.bindings:
            for dep_name in binding.upstream_cells():
                if cell_roles.get(dep_name) != "SUPPORT":
                    continue
                dep_raw = completed.get(dep_name, {}).get("raw_output", {})
                if isinstance(dep_raw, dict) and dep_raw.get("error"):
                    return (
                        f"Skipped due to upstream SUPPORT cell '{dep_name}' failure: "
                        f"{dep_raw['error']}"
                    )
        return None

    @staticmethod
    def _evaluate_when_conditions(
        cell: CellSpec,
        completed: Dict[str, Dict[str, Any]],
    ) -> Optional[Dict[str, Any]]:
        for binding in cell.bindings:
            if binding.condition is None or binding.cell is None:
                continue
            upstream = completed.get(binding.cell, {})
            if binding.field == "score":
                actual: Any = upstream.get("score")
            elif binding.field is not None:
                dep_raw = upstream.get("raw_output", {})
                actual = dep_raw.get(binding.field) if isinstance(dep_raw, dict) else None
            else:
                actual = upstream.get("raw_output")

            if _matches_when_condition(actual, binding.condition.value):
                static_output = copy.deepcopy(binding.condition.result)
                static_score = _coerce_score_value(static_output.get("score", 0))
                return {"score": static_score, "raw_output": static_output}
        return None

    @staticmethod
    def _resolve_cell_bindings(
        cell: CellSpec,
        completed: Dict[str, Dict[str, Any]],
    ) -> tuple[Dict[str, Any], Dict[str, Any]]:
        prompt_bindings: Dict[str, Any] = {}
        formula_bindings: Dict[str, Any] = {}

        for binding in cell.bindings:
            value = BCPCalculator._extract_binding_value(binding, completed)
            formula_bindings[binding.alias] = value
            if binding.inject:
                prompt_bindings[binding.alias] = value

        return prompt_bindings, formula_bindings

    @staticmethod
    def _extract_binding_value(
        binding: BindingSpec,
        completed: Dict[str, Dict[str, Any]],
    ) -> Any:
        if binding.static_value is not None:
            return binding.static_value
        if binding.serialize_cells:
            combined = {
                cell_name: completed.get(cell_name, {}).get("raw_output", {})
                for cell_name in binding.serialize_cells
            }
            return json.dumps(combined, ensure_ascii=False)
        if binding.cell is None:
            return ""
        upstream = completed.get(binding.cell, {})
        if binding.field == "score":
            return upstream.get("score", 0)
        dep_raw = upstream.get("raw_output", {})
        if binding.field is not None:
            field_val: Any = dep_raw.get(binding.field, []) if isinstance(dep_raw, dict) else []
            if isinstance(field_val, (dict, list)):
                return json.dumps(field_val, ensure_ascii=False)
            return field_val
        return json.dumps(dep_raw, ensure_ascii=False)

    def _compute_cell_score(
        self,
        cell: CellSpec,
        raw_output: Dict[str, Any],
        formula_bindings: Dict[str, Any],
        step_logger: StepLogger,
    ) -> Number:
        if cell.score_formula:
            try:
                formula_output = {} if cell.evaluate_formula_from_bindings_only else raw_output
                return self.formula_evaluator.evaluate(
                    formula=cell.score_formula,
                    output=formula_output,
                    bindings=formula_bindings,
                )
            except Exception as exc:
                step_logger.warning(f"Score formula evaluation failed: {exc}")
                if isinstance(raw_output, dict) and "score" in raw_output:
                    fallback = _coerce_score_value(raw_output["score"])
                    step_logger.info(f"Using 'score' field from output: {fallback}")
                    return fallback
                return 0
        if isinstance(raw_output, dict) and "score" in raw_output:
            return _coerce_score_value(raw_output["score"])
        return 0
