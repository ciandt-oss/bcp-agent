"""
FastAPI server for the BCP Calculator API.
"""

import logging
import os
import threading
import uuid
from collections import OrderedDict
from typing import Any, Dict, Optional

from fastapi import BackgroundTasks, FastAPI, HTTPException

from ..bcp import DEFAULT_VERSION, BCPCalculator, list_pipelines, resolve_pipeline, setup_logger
from .models import JobStatus, StoryRequest, VersionsResponse

DEFAULT_MAX_STORED_JOBS: int = 500

jobs: OrderedDict[str, Dict[str, Any]] = OrderedDict()
_jobs_lock = threading.Lock()


def _max_stored_jobs() -> int:
    raw = os.environ.get("BCP_MAX_JOBS", "").strip()
    if raw:
        try:
            parsed = int(raw)
            if parsed > 0:
                return parsed
        except ValueError:
            pass
    return DEFAULT_MAX_STORED_JOBS


def _evict_excess_jobs(max_jobs: int) -> None:
    while len(jobs) >= max_jobs:
        evict_key = next(
            (key for key, entry in jobs.items() if entry.get("status") in ("completed", "failed")),
            next(iter(jobs)),
        )
        jobs.pop(evict_key, None)


app = FastAPI(
    title="BCP Calculator API",
    description="API for calculating Business Complexity Points (BCP) of user stories",
    version="1.0.0",
)


@app.get("/")
def read_root() -> Dict[str, str]:
    """Root endpoint returning API information."""
    return {
        "name": "BCP Calculator API",
        "version": "1.0.0",
        "description": "API for calculating Business Complexity Points (BCP) of user stories",
    }


@app.get("/versions", response_model=VersionsResponse)
def get_versions() -> Dict[str, Any]:
    """Return metadata for all supported BCP pipeline versions."""
    return {
        "default": DEFAULT_VERSION,
        "versions": list_pipelines(),
    }


@app.post("/calculate", response_model=Dict[str, str])
def calculate_bcp(story: StoryRequest, background_tasks: BackgroundTasks) -> Dict[str, str]:
    """Start BCP calculation job after synchronously validating the requested version."""
    try:
        resolve_pipeline(story.version)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    job_id = str(uuid.uuid4())
    with _jobs_lock:
        _evict_excess_jobs(_max_stored_jobs())
        jobs[job_id] = {"status": "pending", "result": None}

    task_kwargs: Dict[str, Any] = {
        "job_id": job_id,
        "story_content": story.content,
        "provider": story.provider,
    }
    if story.version is not None:
        task_kwargs["version"] = story.version
    if story.model_name is not None:
        task_kwargs["model_name"] = story.model_name

    background_tasks.add_task(process_bcp_calculation, **task_kwargs)

    return {"job_id": job_id}


@app.get("/status/{job_id}", response_model=JobStatus)
def get_status(job_id: str) -> Dict[str, Any]:
    """Get job status and results if complete."""
    with _jobs_lock:
        if job_id not in jobs:
            raise HTTPException(status_code=404, detail="Job not found")
        entry = dict(jobs[job_id])

    return {
        "job_id": job_id,
        "status": entry["status"],
        "warnings": entry.get("warnings"),
        "result": entry.get("result"),
        "error": entry.get("error"),
    }


def process_bcp_calculation(
    job_id: str,
    story_content: str,
    provider: str,
    version: Optional[str] = None,
    model_name: Optional[str] = None,
) -> None:
    """Process BCP calculation in background."""
    logger = setup_logger(logging.INFO)

    try:
        with _jobs_lock:
            if job_id in jobs:
                jobs[job_id]["status"] = "processing"

        calculator = BCPCalculator(
            logger,
            provider_name=provider,
            version=version,
            model_name=model_name,
        )
        result = calculator.calculate_bcp(story_content)

        with _jobs_lock:
            jobs[job_id] = {
                "status": "completed",
                "result": result,
                "warnings": result.get("warnings", []),
            }
    except Exception as exc:
        logger.error(f"Error calculating BCP: {str(exc)}")
        with _jobs_lock:
            jobs[job_id] = {"status": "failed", "error": str(exc)}
