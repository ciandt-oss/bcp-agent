#!/usr/bin/env python3
"""
BCP Calculator - Standalone MCP HTTP Server

Runs the MCP server using Streamable HTTP transport without mutating process environment variables.
"""

import argparse
import asyncio
import logging
import os
from typing import Any, Dict, Optional

from dotenv import load_dotenv
from mcp.server.mcpserver import MCPServer

from src.bcp.bcp_calculator import BCPCalculator
from src.bcp.logger import setup_logger
from src.bcp.pipelines import DEFAULT_VERSION, list_pipelines, resolve_pipeline

default_logger = setup_logger(logging.INFO)


def parse_arguments() -> argparse.Namespace:
    """Parse CLI arguments for the standalone MCP HTTP server."""
    parser = argparse.ArgumentParser(description="Start the BCP MCP HTTP server.")
    parser.add_argument(
        "--host",
        type=str,
        default=os.environ.get("MCP_HTTP_HOST", "0.0.0.0"),
        help="Host to bind the MCP server (default: 0.0.0.0)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("MCP_HTTP_PORT", "51617")),
        help="Port to bind the MCP server (default: 51617)",
    )
    parser.add_argument(
        "--allowed-origins",
        type=str,
        default=os.environ.get("MCP_ALLOWED_ORIGINS", "*"),
        help="Comma-separated list of allowed origins for CORS (default: *)",
    )
    return parser.parse_args()


def _build_calculator_overrides(
    effective_provider: str,
    api_key: Optional[str] = None,
    model_name: Optional[str] = None,
    flow_client_secret: Optional[str] = None,
    flow_base_url: Optional[str] = None,
    flow_tenant: Optional[str] = None,
    flow_agent: Optional[str] = None,
) -> Dict[str, Optional[str]]:
    resolved_api_key = api_key
    resolved_base_url: Optional[str] = None
    resolved_region: Optional[str] = None
    resolved_flow_tenant: Optional[str] = None
    resolved_flow_agent: Optional[str] = None

    if effective_provider == "bedrock":
        if flow_base_url:
            resolved_region = flow_base_url
    elif effective_provider == "flow-openai":
        if flow_base_url:
            resolved_base_url = flow_base_url
        if flow_tenant:
            resolved_flow_tenant = flow_tenant
        if flow_agent:
            resolved_flow_agent = flow_agent
        if not resolved_api_key and flow_client_secret:
            resolved_api_key = flow_client_secret

    return {
        "model_name": model_name,
        "api_key": resolved_api_key,
        "base_url": resolved_base_url,
        "flow_tenant": resolved_flow_tenant,
        "flow_agent": resolved_flow_agent,
        "region": resolved_region,
    }


def _run_http_calculation(
    logger: logging.Logger,
    story_content: str,
    effective_provider: str,
    version: Optional[str],
    overrides: Dict[str, Optional[str]],
) -> Dict[str, Any]:
    calculator = BCPCalculator(
        logger,
        provider_name=effective_provider,
        version=version,
        model_name=overrides["model_name"],
        api_key=overrides["api_key"],
        base_url=overrides["base_url"],
        flow_tenant=overrides["flow_tenant"],
        flow_agent=overrides["flow_agent"],
        region=overrides["region"],
    )
    return calculator.calculate_bcp(story_content)


async def list_bcp_versions() -> Dict[str, Any]:
    """List supported BCP pipeline versions, default version, and validated models."""
    return {
        "default": DEFAULT_VERSION,
        "versions": list_pipelines(),
    }


async def _execute_calculate_bcp(
    logger: logging.Logger,
    story_content: str,
    provider: Optional[str] = None,
    version: Optional[str] = None,
    api_key: Optional[str] = None,
    model_name: Optional[str] = None,
    flow_client_id: Optional[str] = None,
    flow_client_secret: Optional[str] = None,
    flow_base_url: Optional[str] = None,
    flow_tenant: Optional[str] = None,
    flow_agent: Optional[str] = None,
) -> Dict[str, Any]:
    del flow_client_id
    resolve_pipeline(version)
    effective_provider = (provider or os.environ.get("BCP_PROVIDER") or "openai").lower()
    overrides = _build_calculator_overrides(
        effective_provider=effective_provider,
        api_key=api_key,
        model_name=model_name,
        flow_client_secret=flow_client_secret,
        flow_base_url=flow_base_url,
        flow_tenant=flow_tenant,
        flow_agent=flow_agent,
    )
    result = await asyncio.to_thread(
        _run_http_calculation,
        logger,
        story_content,
        effective_provider,
        version,
        overrides,
    )
    return {"result": result}


async def calculate_bcp(
    story_content: str,
    provider: Optional[str] = None,
    version: Optional[str] = None,
    api_key: Optional[str] = None,
    model_name: Optional[str] = None,
    flow_client_id: Optional[str] = None,
    flow_client_secret: Optional[str] = None,
    flow_base_url: Optional[str] = None,
    flow_tenant: Optional[str] = None,
    flow_agent: Optional[str] = None,
) -> Dict[str, Any]:
    """Calculate BCP via MCP HTTP tool without mutating process environment variables."""
    return await _execute_calculate_bcp(
        logger=default_logger,
        story_content=story_content,
        provider=provider,
        version=version,
        api_key=api_key,
        model_name=model_name,
        flow_client_id=flow_client_id,
        flow_client_secret=flow_client_secret,
        flow_base_url=flow_base_url,
        flow_tenant=flow_tenant,
        flow_agent=flow_agent,
    )


def create_mcp_server(logger: Optional[logging.Logger] = None) -> MCPServer:
    """Create and configure the MCPServer instance with BCP tools."""
    server_logger = logger or default_logger
    mcp = MCPServer("bcp-calculator-mcp")

    @mcp.tool(name="list_bcp_versions")
    async def list_bcp_versions_tool() -> Dict[str, Any]:
        """List supported BCP pipeline versions, default version, and validated models."""
        return await list_bcp_versions()

    @mcp.tool(name="calculate_bcp")
    async def calculate_bcp_tool(
        story_content: str,
        provider: Optional[str] = None,
        version: Optional[str] = None,
        api_key: Optional[str] = None,
        model_name: Optional[str] = None,
        flow_client_id: Optional[str] = None,
        flow_client_secret: Optional[str] = None,
        flow_base_url: Optional[str] = None,
        flow_tenant: Optional[str] = None,
        flow_agent: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Calculate BCP via MCP tool.

        Args:
            story_content: User story content.
            provider: Optional provider (openai, claude, flow-openai, bedrock, openrouter, huggingface).
            version: Optional BCP version (13d, simplified-v2, simplified-v1, independent, fp-snap).
            api_key: Optional provider API key override for this call.
            model_name: Optional model name override for this call.
            flow_client_id: Optional Flow client ID (retained for backward compatibility).
            flow_client_secret: Optional Flow JWT/secret fallback when api_key is omitted.
            flow_base_url: Optional base URL override (for flow-openai) or region override (for bedrock).
            flow_tenant: Optional Flow tenant override for this call.
            flow_agent: Optional Flow agent override for this call.
        """
        return await _execute_calculate_bcp(
            logger=server_logger,
            story_content=story_content,
            provider=provider,
            version=version,
            api_key=api_key,
            model_name=model_name,
            flow_client_id=flow_client_id,
            flow_client_secret=flow_client_secret,
            flow_base_url=flow_base_url,
            flow_tenant=flow_tenant,
            flow_agent=flow_agent,
        )

    return mcp


def main() -> None:
    """Start the standalone MCP HTTP server using Streamable HTTP transport."""
    load_dotenv()
    args = parse_arguments()

    logger = setup_logger(logging.INFO)
    logger.info(f"Starting MCP HTTP Server on {args.host}:{args.port}")
    logger.info(f"Allowed origins: {args.allowed_origins}")

    mcp = create_mcp_server(logger)
    mcp.run(
        transport="streamable-http",
        host=args.host,
        port=args.port,
        streamable_http_path="/mcp",
    )


if __name__ == "__main__":
    main()
