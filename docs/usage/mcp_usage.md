# MCP Server for BCP Calculator

This guide explains how to use the BCP Calculator as a Model Context Protocol (MCP) server over **stdio** or **Streamable HTTP**.

## Prerequisites

Before using the MCP server, make sure you have:

1. Installed all dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Set up your environment variables:
   ```bash
   cp .env.flow.example .env
   ```
   Then edit `.env` to set `BCP_VERSION` (default: `13d`) and your provider credentials. Supported providers:
   - OpenAI (`openai`): set `OPENAI_API_KEY` and optional `OPENAI_BASE_URL`, `OPENAI_MODEL_NAME` (default: `gpt-6-luna`)
   - Anthropic (`claude`): set `ANTHROPIC_API_KEY` and optional `ANTHROPIC_MODEL_NAME` (default: `claude-sonnet-4-6`)
   - Flow OpenAI (`flow-openai`): set `FLOW_LLM_LITE_HOST`, `FLOW_LITELLM_TOKEN_JWT`, and optional `FLOW_TENANT`, `FLOW_AGENT`, `FLOW_LITELLM_MODEL_NAME`
   - AWS Bedrock (`bedrock`): set `AWS_BEDROCK_REGION` (optional, default: `us-east-1`), optional `FLOW_BEDROCK_MODEL_NAME`, `FLOW_BEDROCK_TEMPERATURE`. Auth via `aws_bedrock_token_generator` (auto-refreshed) or `AWS_BEARER_TOKEN_BEDROCK`
   - OpenRouter (`openrouter`): set `OPENROUTER_API_KEY` (required), optional `OPENROUTER_MODEL_NAME` (default: `openai/gpt-6-luna`), `OPENROUTER_SITE_URL`, `OPENROUTER_APP_TITLE`
   - HuggingFace (`huggingface`): set `HF_TOKEN` (required), optional `HF_MODEL_NAME` (default: `zai-org/GLM-5.2:novita`)

## Exposed MCP Tools

Both `run_mcp.py` (stdio) and `run_mcp_http_server.py` (Streamable HTTP) expose the same two async tools:

### 1. `list_bcp_versions`

Returns the default BCP version and metadata for all 5 supported versions (`13d`, `simplified-v2`, `simplified-v1`, `independent`, `fp-snap`), including `default_model` and `validated_models`:

```json
{
  "default": "13d",
  "versions": [
    {
      "version": "13d",
      "pipeline_id": "bcp-calculator-13dimensions-v2",
      "name": "BCP 13 Dimensions (Decomposed)",
      "aliases": ["13d", "thirteen", "13d-v2", "bcp-calculator-13dimensions-v2"],
      "cell_count": 14,
      "has_maturity": true,
      "default_model": "gpt-6-luna",
      "validated_models": [
        "gpt-6-luna",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "amazon.nova-lite"
      ],
      "description": "10 functional cells + aggregator + 3 NFR + 2 maturity evaluations."
    }
  ]
}
```

### 2. `calculate_bcp`

Calculates BCP for a user story and returns `{"result": { ... }}`, where `result` contains `version`, `pipeline_id`, `model`, `model_validated`, `warnings`, `total_bcp`, `breakdown`, `maturity`, and `cells`.

**Stdio parameters (`run_mcp.py`):**
- `story_content` (`str`, required): User story content
- `provider` (`str`, default: `"openai"`): LLM provider
- `version` (`str | None`, optional): BCP version (`13d`, `simplified-v2`, `simplified-v1`, `independent`, `fp-snap`, or alias). Precedence: `version` argument > `BCP_VERSION` env var > `13d`.
- `model_name` (`str | None`, optional): Per-call model identifier override

**Streamable HTTP parameters (`run_mcp_http_server.py`):**
- All stdio parameters (`story_content`, `provider`, `version`, `model_name`) — when `provider` is omitted, defaults to `BCP_PROVIDER` env var or `"openai"`.
- Optional per-call credential/endpoint overrides: `api_key`, `flow_client_id`, `flow_client_secret`, `flow_base_url` (mapped to `region` for `bedrock` or `base_url` for `flow-openai`), `flow_tenant`, `flow_agent`.

### Concurrency, Non-Blocking Execution & Isolation

- **Synchronous version validation**: Invalid `version` values raise `ValueError` immediately before spawning any worker thread.
- **Non-blocking event loop**: Both servers execute `BCPCalculator` via `await asyncio.to_thread(...)`, keeping the asyncio event loop responsive under concurrent requests.
- **Zero `os.environ` mutation**: All per-call overrides (`version`, `model_name`, `api_key`, `base_url`, `region`, `flow_tenant`, `flow_agent`) are passed directly into `BCPCalculator(...)` per invocation. Concurrent calls with different versions, models, or credentials never leak state into `os.environ`.

### Model Governance & Prompt Overrides

- Official validated models for `13d` (at `temperature=0`): `gpt-6-luna` (default — automatically applies `src/bcp/prompts/thirteen/overrides/gpt-6-luna/`), `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, and `amazon.nova-lite`.
- Calibrated reference models for other versions: `mistral-small-2503` (`simplified-v2`) and `gpt-4o-mini` (`simplified-v1`, `independent`, `fp-snap`).
- Unvalidated models still execute and return `"model_validated": false` alongside explicit non-blocking warnings in `"warnings"` stating that score variation (CV) may be high.

## Starting the MCP Server (stdio)

You can start the MCP server locally using stdio transport:

```bash
python run_mcp.py
```

This mode is useful for desktop clients that spawn the server process.

## Starting the MCP Server (Streamable HTTP)

To run the MCP server as a standalone HTTP service (remote-friendly):

```bash
python run_mcp_http_server.py --host 0.0.0.0 --port 51617
```

Notes:
- Allowed origins default to `"*"`. You can override with `--allowed-origins` or `MCP_ALLOWED_ORIGINS`.
- Provider and version defaults are read from `.env` (`BCP_PROVIDER`, `BCP_VERSION`). MCP requests can safely override `provider`, `version`, `model_name`, and credentials per-call without mutating process environment variables.

## MCP Client Examples

### Stdio Client Configuration

Configure MCP clients (e.g., continue.dev) to call the BCP tools via stdio:

```json
    "bcp": {
        "command": "~/cit/flow/github/flow-ciandt/bcp-agent/.venv/bin/python",
        "args": [
            "~/cit/flow/github/flow-ciandt/bcp-agent/run_mcp.py"
        ],
        "env": {
            "OPENAI_API_KEY": "${OPENAI_API_KEY}",
            "BCP_VERSION": "13d"
        },
        "type": "stdio"
    }
```

### HTTP Client Usage

For HTTP clients, point them to the MCP HTTP server URL (`http://localhost:51617/mcp`). Specific configuration varies by client; consult your MCP client documentation. A common approach is using the MCP Inspector to connect to `http://localhost:51617/mcp`.
