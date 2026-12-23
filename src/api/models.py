"""
Pydantic models for the BCP Calculator API.
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

MAX_STORY_CONTENT_LENGTH: int = 50_000


class StoryRequest(BaseModel):
    """Request model for BCP calculation."""

    content: str = Field(
        ...,
        min_length=1,
        max_length=MAX_STORY_CONTENT_LENGTH,
        description="User story content",
    )
    provider: str = Field("openai", description="LLM provider to use")
    version: Optional[str] = Field(
        None,
        description="BCP pipeline version (defaults to BCP_VERSION env var or '13d')",
    )
    model_name: Optional[str] = Field(
        None,
        description="Optional model name override for the selected provider",
    )


class JobStatus(BaseModel):
    """Response model for job status."""

    job_id: str = Field(..., description="Unique identifier for the job")
    status: str = Field(
        ...,
        description="Current status of the job (pending, processing, completed, failed)",
    )
    warnings: Optional[List[str]] = Field(
        None,
        description="Model governance or execution warnings",
    )
    result: Optional[Dict[str, Any]] = Field(
        None,
        description="Results of the BCP calculation if completed",
    )
    error: Optional[str] = Field(None, description="Error message if job failed")


class VersionInfo(BaseModel):
    """Metadata describing a single supported BCP pipeline version."""

    version: str = Field(..., description="Canonical BCP pipeline version identifier")
    pipeline_id: str = Field(..., description="Internal pipeline identifier")
    name: str = Field(..., description="Human-readable pipeline name")
    aliases: List[str] = Field(..., description="Accepted aliases for this pipeline version")
    cell_count: int = Field(..., description="Number of execution cells in the pipeline")
    has_maturity: bool = Field(
        ...,
        description="Whether the pipeline evaluates CMS and IMS maturity",
    )
    default_model: str = Field(..., description="Default calibrated model for this pipeline")
    validated_models: List[str] = Field(
        ...,
        description="Validated models approved for this pipeline",
    )
    description: str = Field(..., description="Summary of how the pipeline scores stories")


class VersionsResponse(BaseModel):
    """Response model for listing supported BCP pipeline versions."""

    default: str = Field(..., description="Default BCP pipeline version")
    versions: List[VersionInfo] = Field(..., description="Available BCP pipeline versions")
