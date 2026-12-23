import asyncio
import logging
from typing import Any, Dict, Optional

from mcp.server.mcpserver import MCPServer

from src.bcp.bcp_calculator import BCPCalculator
from src.bcp.logger import setup_logger
from src.bcp.pipelines import DEFAULT_VERSION, list_pipelines, resolve_pipeline

mcp = MCPServer("bcp-calculator-mcp")

logger = setup_logger(logging.INFO)


def _run_calculation(
    story_content: str,
    provider: str,
    version: Optional[str],
    model_name: Optional[str],
) -> Dict[str, Any]:
    calculator = BCPCalculator(
        logger,
        provider_name=provider,
        version=version,
        model_name=model_name,
    )
    return calculator.calculate_bcp(story_content)


@mcp.tool()
async def list_bcp_versions() -> Dict[str, Any]:
    """List supported BCP pipeline versions, default version, and validated models."""
    return {
        "default": DEFAULT_VERSION,
        "versions": list_pipelines(),
    }


@mcp.tool()
async def calculate_bcp(
    story_content: str,
    provider: str = "openai",
    version: Optional[str] = None,
    model_name: Optional[str] = None,
) -> Dict[str, Any]:
    """Calculate BCP for a user story asynchronously off the event loop.

    Args:
        story_content: User story content.
        provider: LLM provider to use (openai, claude, flow-openai, bedrock, openrouter, huggingface).
        version: Optional BCP version (13d, simplified-v2, simplified-v1, independent, fp-snap).
        model_name: Optional model name override for this calculation.
    """
    resolve_pipeline(version)
    result = await asyncio.to_thread(
        _run_calculation,
        story_content,
        provider,
        version,
        model_name,
    )
    return {"result": result}


if __name__ == "__main__":
    logger.info("MCP Server starting...")
    mcp.run(transport="stdio")
