"""Declarative registry of BCP calculation pipelines."""

import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class WhenCondition:
    """Short-circuit condition that skips LLM execution when an upstream field matches."""

    value: Any
    result: Dict[str, Any]


@dataclass(frozen=True)
class BindingSpec:
    """Declares how an upstream cell output or static value binds into a downstream cell."""

    alias: str
    cell: Optional[str] = None
    field: Optional[str] = None
    condition: Optional[WhenCondition] = None
    serialize_cells: tuple[str, ...] = ()
    static_value: Optional[str] = None
    inject: bool = True

    def upstream_cells(self) -> tuple[str, ...]:
        """Return all upstream cell names this binding depends on."""
        if self.serialize_cells:
            return self.serialize_cells
        if self.cell:
            return (self.cell,)
        return ()


@dataclass(frozen=True)
class CellSpec:
    """Declarative specification of a single execution cell within a pipeline."""

    name: str
    display_name: str
    role: str
    prompt: str
    score_formula: Optional[str] = None
    bindings: tuple[BindingSpec, ...] = ()
    breakdown_key: Optional[str] = None
    maturity_key: Optional[str] = None
    evaluate_formula_from_bindings_only: bool = False


@dataclass(frozen=True)
class PipelineSpec:
    """Declarative specification of a complete BCP calculation pipeline."""

    version: str
    pipeline_id: str
    name: str
    description: str
    aliases: tuple[str, ...]
    cells: tuple[CellSpec, ...]
    score_formula: str
    default_model: str
    validated_models: tuple[str, ...] = ()
    has_maturity: bool = True

    @property
    def approved_models(self) -> tuple[str, ...]:
        """Return validated models when declared, otherwise the pipeline default model."""
        return self.validated_models if self.validated_models else (self.default_model,)


_THIRTEEN_FUNCTIONAL_DIMENSIONS: tuple[tuple[str, str, str, str], ...] = (
    (
        "business_rules",
        "Business Rules",
        "business-rules.md",
        "sum(scores_extracted)",
    ),
    (
        "interface_elements",
        "Interface Elements",
        "interface-elements.md",
        "ceil(count(static_elements)/5)*static_weight + ceil(count(dynamic_elements)/5)*dynamic_weight",
    ),
    (
        "solution_variabilities",
        "Solution Variabilities",
        "solution-variabilities.md",
        "dimension_solution_variabilities",
    ),
    (
        "domain_entities",
        "Domain Entities",
        "domain-entities.md",
        "dimension_domain_entities",
    ),
    (
        "new_domain_entities",
        "New Domain Entities",
        "new-domain-entities.md",
        "2*ceil(count(block_a_modified)/3) + 5*ceil(count(block_b_new)/3)",
    ),
    (
        "roles_permissions",
        "Roles & Permissions",
        "roles-permissions.md",
        "dimension_roles_permissions",
    ),
    (
        "boundaries",
        "Boundaries",
        "boundaries.md",
        "sum(scores_extracted)",
    ),
    (
        "background_processes",
        "Background Processes",
        "background-processes.md",
        "dimension_background_processes",
    ),
    (
        "notifications",
        "Notifications",
        "notifications.md",
        "count(notification_events)",
    ),
    (
        "audits",
        "Audits",
        "audits.md",
        "count(audited_entities)",
    ),
)


def _non_functional_skip(score: int) -> WhenCondition:
    return WhenCondition(
        value=False,
        result={
            "score": score,
            "items": [],
            "summary": f"Non-functional story — Score: {score}",
        },
    )


def _build_thirteen_pipeline() -> PipelineSpec:
    functional_cells = tuple(
        CellSpec(
            name=f"functional_{dim_name}",
            display_name=display_name,
            role="SCORING",
            prompt=f"thirteen/functional/{prompt_file}",
            score_formula=formula,
            breakdown_key=dim_name,
        )
        for dim_name, display_name, prompt_file, formula in _THIRTEEN_FUNCTIONAL_DIMENSIONS
    )
    aggregator_bindings = tuple(
        BindingSpec(
            alias=f"dim_{dim_name}",
            cell=f"functional_{dim_name}",
            field="score",
        )
        for dim_name, _, _, _ in _THIRTEEN_FUNCTIONAL_DIMENSIONS
    )
    aggregator_formula = " + ".join(
        f"dim_{dim_name}" for dim_name, _, _, _ in _THIRTEEN_FUNCTIONAL_DIMENSIONS
    )
    maturity_bindings = (
        BindingSpec(alias="functional_scoring", cell="functional_aggregator"),
        BindingSpec(alias="nfr_scoring", cell="nfr_scoring"),
    )

    cells = functional_cells + (
        CellSpec(
            name="nfr_scoring",
            display_name="NFR BCP (3 dimensions)",
            role="SCORING",
            prompt="thirteen/nfr-scoring.md",
            score_formula=(
                "dimension_quality_attributes + dimension_security_compliance + "
                "dimension_user_experience_accessibility"
            ),
            breakdown_key="nfr",
        ),
        CellSpec(
            name="functional_aggregator",
            display_name="Functional Aggregator",
            role="SCORING",
            prompt="thirteen/functional/aggregator.md",
            score_formula=aggregator_formula,
            bindings=aggregator_bindings,
            breakdown_key=None,
            evaluate_formula_from_bindings_only=True,
        ),
        CellSpec(
            name="complexity_maturity",
            display_name="Complexity Maturity",
            role="EVALUATION",
            prompt="thirteen/complexity-maturity.md",
            bindings=maturity_bindings,
            maturity_key="complexity",
        ),
        CellSpec(
            name="invest_maturity",
            display_name="INVEST Maturity",
            role="EVALUATION",
            prompt="thirteen/invest-maturity.md",
            bindings=maturity_bindings,
            maturity_key="invest",
        ),
    )

    return PipelineSpec(
        version="13d",
        pipeline_id="bcp-calculator-13dimensions-v2",
        name="BCP 13 Dimensions (Decomposed)",
        description="10 functional cells + aggregator + 3 NFR + 2 maturity evaluations.",
        aliases=("13d", "thirteen", "13d-v2", "bcp-calculator-13dimensions-v2"),
        cells=cells,
        score_formula="functional_aggregator.score + nfr_scoring.score",
        default_model="gpt-6-luna",
        validated_models=(
            "gpt-6-luna",
            "gemini-3.5-flash-lite",
            "gemini-3.1-flash-lite",
            "amazon.nova-lite",
        ),
        has_maturity=True,
    )


def _build_simplified_v2_pipeline() -> PipelineSpec:
    maturity_bindings = (
        BindingSpec(
            alias="functional_scoring",
            serialize_cells=("business_rules", "interface_elements", "boundaries"),
        ),
        BindingSpec(
            alias="nfr_scoring",
            static_value="N/A (not evaluated in BCP Simplified V2)",
        ),
    )

    return PipelineSpec(
        version="simplified-v2",
        pipeline_id="bcp-calculator-simplified-v2",
        name="BCP Simplified V2",
        description=(
            "No preparatory cell: each dimension scores the story directly "
            "(business rules, interface elements, boundaries), then maturity is evaluated."
        ),
        aliases=("simplified-v2", "bcp-simplified-v2", "bcp-calculator-simplified-v2"),
        cells=(
            CellSpec(
                name="business_rules",
                display_name="Business Rules",
                role="SCORING",
                prompt="bcp-simplified-v2/business-rules.md",
                score_formula="sum(scores_extracted)",
                breakdown_key="business_rules",
            ),
            CellSpec(
                name="interface_elements",
                display_name="Interface Elements",
                role="SCORING",
                prompt="bcp-simplified-v2/interface-elements.md",
                score_formula=(
                    "ceil(count(static_elements)/5)*static_weight + "
                    "ceil(count(dynamic_elements)/5)*dynamic_weight"
                ),
                breakdown_key="interface_elements",
            ),
            CellSpec(
                name="boundaries",
                display_name="Boundaries",
                role="SCORING",
                prompt="bcp-simplified-v2/boundaries.md",
                score_formula="sum(scores_extracted)",
                breakdown_key="boundaries",
            ),
            CellSpec(
                name="complexity_maturity",
                display_name="Complexity Maturity",
                role="EVALUATION",
                prompt="bcp-simplified-v2/complexity-maturity.md",
                bindings=maturity_bindings,
                maturity_key="complexity",
            ),
            CellSpec(
                name="invest_maturity",
                display_name="INVEST Maturity",
                role="EVALUATION",
                prompt="bcp-simplified-v2/invest-maturity.md",
                bindings=maturity_bindings,
                maturity_key="invest",
            ),
        ),
        score_formula="business_rules.score + interface_elements.score + boundaries.score",
        default_model="mistral-small-2503",
        validated_models=(),
        has_maturity=True,
    )


def _build_simplified_v1_pipeline() -> PipelineSpec:
    maturity_bindings = (
        BindingSpec(alias="business", cell="business", inject=False),
        BindingSpec(alias="interface", cell="interface", inject=False),
        BindingSpec(alias="integration", cell="integration", inject=False),
    )

    return PipelineSpec(
        version="simplified-v1",
        pipeline_id="bcp-calculator-simplified-v1",
        name="BCP Simplified",
        description=(
            "A preparatory cell extracts logical rules, interface elements, and integrations "
            "first. Each dimension then scores only its own slice."
        ),
        aliases=(
            "simplified-v1",
            "simplified",
            "bcp-simplified",
            "bcp-calculator-simplified-v1",
        ),
        cells=(
            CellSpec(
                name="break_elements",
                display_name="Break Elements",
                role="SUPPORT",
                prompt="bcp-simplified/break-elements.md",
            ),
            CellSpec(
                name="business",
                display_name="Business Rules",
                role="SCORING",
                prompt="bcp-simplified/business.md",
                bindings=(
                    BindingSpec(alias="elements", cell="break_elements", field="logicalRules"),
                ),
                breakdown_key="business",
            ),
            CellSpec(
                name="interface",
                display_name="Interface Elements",
                role="SCORING",
                prompt="bcp-simplified/interface.md",
                bindings=(
                    BindingSpec(
                        alias="elements",
                        cell="break_elements",
                        field="interfaceElements",
                    ),
                ),
                breakdown_key="interface",
            ),
            CellSpec(
                name="integration",
                display_name="External Integrations",
                role="SCORING",
                prompt="bcp-simplified/integration.md",
                bindings=(
                    BindingSpec(alias="elements", cell="break_elements", field="integrations"),
                ),
                breakdown_key="integration",
            ),
            CellSpec(
                name="complexity_maturity",
                display_name="Complexity Maturity",
                role="EVALUATION",
                prompt="bcp-simplified/complexity-maturity.md",
                bindings=maturity_bindings,
                maturity_key="complexity",
            ),
            CellSpec(
                name="invest_maturity",
                display_name="INVEST Maturity",
                role="EVALUATION",
                prompt="bcp-simplified/invest-maturity.md",
                bindings=maturity_bindings,
                maturity_key="invest",
            ),
        ),
        score_formula="business.score + interface.score + integration.score",
        default_model="gpt-4o-mini",
        validated_models=(),
        has_maturity=True,
    )


def _build_independent_pipeline() -> PipelineSpec:
    maturity_bindings = (
        BindingSpec(alias="business", cell="business", inject=False),
        BindingSpec(alias="interface", cell="interface", inject=False),
        BindingSpec(alias="integration", cell="integration", inject=False),
    )

    return PipelineSpec(
        version="independent",
        pipeline_id="bcp-calculator-independent-v1",
        name="BCP Independent Scoring",
        description="Each dimension cell reads the story directly and scores it independently.",
        aliases=(
            "independent",
            "bcp-independent",
            "independent-v1",
            "bcp-calculator-independent-v1",
        ),
        cells=(
            CellSpec(
                name="context_hints",
                display_name="Context & Hints",
                role="SUPPORT",
                prompt="bcp-independent/context-hints.md",
            ),
            CellSpec(
                name="business",
                display_name="Business Rules",
                role="SCORING",
                prompt="bcp-independent/business.md",
                bindings=(
                    BindingSpec(
                        alias="isFunctional",
                        cell="context_hints",
                        field="isFunctional",
                        inject=False,
                        condition=_non_functional_skip(0),
                    ),
                ),
                breakdown_key="business",
            ),
            CellSpec(
                name="interface",
                display_name="Interface Elements",
                role="SCORING",
                prompt="bcp-independent/interface.md",
                bindings=(
                    BindingSpec(
                        alias="isFunctional",
                        cell="context_hints",
                        field="isFunctional",
                        inject=False,
                        condition=_non_functional_skip(0),
                    ),
                ),
                breakdown_key="interface",
            ),
            CellSpec(
                name="integration",
                display_name="External Integrations",
                role="SCORING",
                prompt="bcp-independent/integration.md",
                bindings=(
                    BindingSpec(
                        alias="isFunctional",
                        cell="context_hints",
                        field="isFunctional",
                        inject=False,
                        condition=_non_functional_skip(1),
                    ),
                ),
                breakdown_key="integration",
            ),
            CellSpec(
                name="complexity_maturity",
                display_name="Complexity Maturity",
                role="EVALUATION",
                prompt="bcp-independent/complexity-maturity.md",
                bindings=maturity_bindings,
                maturity_key="complexity",
            ),
            CellSpec(
                name="invest_maturity",
                display_name="INVEST Maturity",
                role="EVALUATION",
                prompt="bcp-independent/invest-maturity.md",
                bindings=maturity_bindings,
                maturity_key="invest",
            ),
        ),
        score_formula="business.score + interface.score + integration.score",
        default_model="gpt-4o-mini",
        validated_models=(),
        has_maturity=True,
    )


def _build_fp_snap_pipeline() -> PipelineSpec:
    return PipelineSpec(
        version="fp-snap",
        pipeline_id="bcp-calculator-snap-v1",
        name="Function Points + SNAP",
        description=(
            "Measures functional size using IFPUG Function Point Analysis and non-functional "
            "size using SNAP. Both cells run in parallel."
        ),
        aliases=("fp-snap", "snap", "fp-snap-v1", "bcp-calculator-snap-v1"),
        cells=(
            CellSpec(
                name="fp_scoring",
                display_name="Function Points (IFPUG)",
                role="SCORING",
                prompt="fp-snap/fp-scoring.md",
                score_formula=(
                    "dimension_ilf + dimension_eif + dimension_ei + dimension_eo + dimension_eq"
                ),
                breakdown_key="fp_scoring",
            ),
            CellSpec(
                name="snap_scoring",
                display_name="SNAP (Non-functional)",
                role="SCORING",
                prompt="fp-snap/snap-scoring.md",
                score_formula=(
                    "dimension_data_operations + dimension_interface_design + "
                    "dimension_technical_environment + dimension_architecture"
                ),
                breakdown_key="snap_scoring",
            ),
        ),
        score_formula="fp_scoring.score + snap_scoring.score",
        default_model="gpt-4o-mini",
        validated_models=(),
        has_maturity=False,
    )


DEFAULT_VERSION: str = "13d"

SUPPORTED_VERSIONS: tuple[str, ...] = (
    "13d",
    "simplified-v2",
    "simplified-v1",
    "independent",
    "fp-snap",
)

PIPELINES: Dict[str, PipelineSpec] = {
    "13d": _build_thirteen_pipeline(),
    "simplified-v2": _build_simplified_v2_pipeline(),
    "simplified-v1": _build_simplified_v1_pipeline(),
    "independent": _build_independent_pipeline(),
    "fp-snap": _build_fp_snap_pipeline(),
}

_ALIAS_INDEX: Dict[str, PipelineSpec] = {}
for _pipeline in PIPELINES.values():
    _ALIAS_INDEX[_pipeline.version.lower()] = _pipeline
    _ALIAS_INDEX[_pipeline.pipeline_id.lower()] = _pipeline
    for _alias in _pipeline.aliases:
        _ALIAS_INDEX[_alias.lower()] = _pipeline


def resolve_pipeline(version: Optional[str] = None) -> PipelineSpec:
    """Resolve a pipeline specification by argument, BCP_VERSION env var, or default."""
    arg_value = version.strip() if isinstance(version, str) else ""
    env_value = os.environ.get("BCP_VERSION", "").strip()
    raw = arg_value or env_value or DEFAULT_VERSION

    pipeline = _ALIAS_INDEX.get(raw.lower())
    if pipeline is None:
        supported = ", ".join(SUPPORTED_VERSIONS)
        raise ValueError(f"Unsupported BCP version: '{raw}'. Supported versions: {supported}")
    return pipeline


def list_pipelines() -> List[Dict[str, Any]]:
    """Return metadata dictionaries for all supported pipelines in canonical order."""
    return [
        {
            "version": spec.version,
            "pipeline_id": spec.pipeline_id,
            "name": spec.name,
            "aliases": list(spec.aliases),
            "cell_count": len(spec.cells),
            "has_maturity": spec.has_maturity,
            "default_model": spec.default_model,
            "validated_models": list(spec.validated_models),
            "description": spec.description,
        }
        for spec in (PIPELINES[version] for version in SUPPORTED_VERSIONS)
    ]
