# AGENTS.md — bcp-agent

## Project Identity

**bcp-agent** is a Python tool that calculates Business Complexity Points (BCP) for user stories across **5 declarative multi-wave pipelines** (`13d` default, `simplified-v2`, `simplified-v1`, `independent`, `fp-snap`) with multiple LLM providers and built-in model governance. It supports CLI, HTTP API, MCP servers (stdio & Streamable HTTP), Python SDK, and two Claude Code skills.

**Language:** Python 3.10+
**Framework:** LangChain 1.4.x + FastAPI
**Package name:** `bcp-calculator` (v0.1.0)
**License:** MIT

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt
pip install -r requirements-dev.txt   # for testing

# 2. Configure environment
cp .env.flow.example .env             # then edit .env with your API keys

# 3. Run the CLI
python run_cli.py tests/data/story1.md

# 4. Or start the API server
python run_api_server.py              # http://127.0.0.1:8000

# 5. Run tests
pytest
```

## Project Structure

```
bcp-agent/
├── run_cli.py                    # CLI entry point
├── run_api_server.py             # HTTP API server launcher
├── run_mcp.py                    # MCP server (stdio)
├── run_mcp_http_server.py        # MCP server (HTTP)
├── run_comparison.py             # Provider comparison tool
├── src/
│   ├── main.py                   # CLI implementation
│   ├── api/                      # FastAPI HTTP API
│   │   ├── server.py             # App + endpoints (/, /versions, /calculate, /status/{job_id})
│   │   └── models.py             # Pydantic models (StoryRequest, JobStatus)
│   ├── bcp/                      # Core BCP calculator
│   │   ├── pipelines.py          # Declarative registry for all 5 BCP versions
│   │   ├── model_utils.py        # Model parameter handling + validated model governance
│   │   ├── bcp_calculator.py     # Multi-version wave-based pipeline orchestrator
│   │   ├── formula_evaluator.py  # Safe AST-based scoring formulas
│   │   ├── prompt_handler.py     # .md prompt template loading + overrides + Jinja2 binding
│   │   ├── llm_providers.py      # LangChain provider abstraction (per-call overrides)
│   │   ├── simple_llm_provider.py # Default httpx-based provider (OpenAI-compatible)
│   │   ├── bedrock_provider.py   # Native AWS Bedrock Converse API provider (httpx)
│   │   ├── logger.py             # Custom logging + StepLogger
│   │   └── prompts/              # 36 .md files across 5 pipelines + overrides/gpt-6-luna/
│   │       ├── thirteen/         # 13d pipeline prompts + overrides/gpt-6-luna/
│   │       ├── bcp-simplified-v2/ # simplified-v2 prompts
│   │       ├── bcp-simplified/   # simplified-v1 prompts
│   │       ├── bcp-independent/  # independent prompts
│   │       └── fp-snap/          # fp-snap prompts
│   └── sdk/                      # Python SDK
│       └── client.py             # BCPClient class (version, model_name, list_versions, compare_versions)
├── skills/                       # Claude Code skills
│   ├── bcp-calculator-13d/       # BCP 13D skill (calls local API)
│   └── bcp-story-writing-coach/  # Story writing coach skill (reviews stories)
├── tests/
│   ├── data/                     # 15 sample stories (story1.md–story15.md)
│   ├── unit/                     # Unit tests
│   ├── integration/              # Integration tests
│   ├── test_bcp_calculator.py    # Calculator tests
│   ├── test_providers.py         # Provider tests
│   └── test_sdk.py               # SDK tests
├── docs/usage/                   # Usage guides (CLI, HTTP, MCP, SDK, Skill)
├── requirements.txt              # Pinned dependencies
├── requirements-dev.txt          # Dev dependencies (pytest, coverage)
├── pyproject.toml                # black, isort, mypy, pytest config
└── setup.py                      # Package setup
```

## Tech Stack

| Component | Technology | Version |
|-----------|-----------|---------|
| Language | Python | 3.10+ |
| LLM Orchestration | LangChain | 1.4.2 |
| HTTP API | FastAPI + Uvicorn | 0.141.1 / 0.53.0 |
| Validation | Pydantic | 2.13.5 |
| Templates | Jinja2 | 3.1.6 |
| Testing | pytest + pytest-cov | 8.3.3 / 5.0.0 |
| Formatting | black | line-length 100 |
| Import sorting | isort | black profile, line-length 100 |
| Type checking | mypy | python 3.10, strict |
| HTTP Client | httpx | (via SimpleLLMProvider) |
| MCP | mcp[cli] | latest |

## LLM Providers

| Provider | Flag | When to use |
|----------|------|-------------|
| OpenAI (default) | `--provider openai` | OpenAI API or any OpenAI-compatible endpoint |
| Claude | `--provider claude` | Anthropic API directly |
| Flow OpenAI | `--provider flow-openai` | CI&T Flow LiteLLM proxy (JWT auth) |
| AWS Bedrock | `--provider bedrock` | Native AWS Bedrock Converse API (httpx, no boto3) |
| OpenRouter | `--provider openrouter` | OpenRouter aggregator (OpenAI-compatible, SimpleLLMProvider) |
| HuggingFace | `--provider huggingface` | HuggingFace inference router (OpenAI-compatible, SimpleLLMProvider) |

**Validated models governance (`temperature=0`):**
- `13d` (default): `gpt-6-luna` (default, automatically applies `src/bcp/prompts/thirteen/overrides/gpt-6-luna/`), `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `amazon.nova-lite`
- `simplified-v2`: `mistral-small-2503` (calibrated reference)
- `simplified-v1`, `independent`, `fp-snap`: `gpt-4o-mini` (calibrated reference)
- Any model outside the approved list (or with `temperature != 0`) still executes, sets `model_validated: False`, and emits non-blocking governance warnings (`warnings` list; CLI `=== WARNINGS ===`) stating score variation (CV) may be high.

**Version precedence:** explicit argument (`--version` / `version`) > `BCP_VERSION` env var > `13d`.

### Environment Variables

Copy one of the `.env.*.example` files to `.env` and fill in your API keys:

| File | Provider |
|------|----------|
| `.env.openai.example` | OpenAI direct |
| `.env.anthropic.example` | Anthropic Claude |
| `.env.flow.example` | Flow LiteLLM proxy |
| `.env.bedrock.example` | AWS Bedrock (native) |
| `.env.openrouter.example` | OpenRouter (OpenAI-compatible aggregator) |
| `.env.huggingface.example` | HuggingFace (OpenAI-compatible router) |
| `.env.llm-provider.example` | Local LLM gateway (no API key) |

Key variables per provider:

**OpenAI:** `OPENAI_API_KEY`, `OPENAI_BASE_URL` (optional), `OPENAI_MODEL_NAME` (default: `gpt-6-luna`)

**Claude:** `ANTHROPIC_API_KEY`, `ANTHROPIC_BASE_URL` (optional), `ANTHROPIC_MODEL_NAME` (default: `claude-sonnet-4-6`), `ANTHROPIC_THINKING` (optional, default: `{"type": "disabled"}` — disables adaptive thinking for determinism), `ANTHROPIC_REASONING_EFFORT` (optional, default: `low` — values: `low`, `medium`, `high`, `xhigh`, `max`)

**Flow OpenAI:** `FLOW_LLM_LITE_HOST`, `FLOW_LITELLM_TOKEN_JWT`, `FLOW_TENANT` (optional), `FLOW_AGENT` (optional), `FLOW_LITELLM_MODEL_NAME` (optional, default: `gpt-6-luna`), `FLOW_LITELLM_MAX_TOKENS` (optional, default: `4096`), `FLOW_LITELLM_TEMPERATURE` (optional, default: `0`)

**AWS Bedrock (native):** `AWS_BEDROCK_REGION` (optional, default: `us-east-1`), `AWS_BEARER_TOKEN_BEDROCK` (optional — static token, otherwise uses `aws_bedrock_token_generator.provide_token()`), `FLOW_BEDROCK_MODEL_NAME` (optional, default: `openai.gpt-5.6-luna`), `FLOW_BEDROCK_MAX_TOKENS` (optional, default: `4096`), `FLOW_BEDROCK_TEMPERATURE` (optional, default: `0`)

**OpenRouter:** `OPENROUTER_API_KEY` (required), `OPENROUTER_MODEL_NAME` (optional, default: `openai/gpt-6-luna`), `OPENROUTER_SITE_URL` (optional — sent as `HTTP-Referer` header), `OPENROUTER_APP_TITLE` (optional — sent as `X-Title` header)

**HuggingFace:** `HF_TOKEN` (required), `HF_MODEL_NAME` (optional, default: `zai-org/GLM-5.2:novita`)

> **Never commit `.env`** — it is gitignored. Use `.env.*.example` files as templates.

## Common Commands

### Run the CLI

```bash
python run_cli.py path/to/story.md [options]
```

| Option | Default | Description |
|--------|---------|-------------|
| `--version` | `BCP_VERSION` or `13d` | BCP version (`13d`, `simplified-v2`, `simplified-v1`, `independent`, `fp-snap`, or alias) |
| `--list-versions` | off | Print all 5 supported versions, default models, and validated models, then exit |
| `--model` | provider default | Override model identifier for this run |
| `--provider` | `openai` | LLM provider (`openai`, `claude`, `flow-openai`, `bedrock`, `openrouter`, `huggingface`) |
| `--format` | `json` | Output format (`json` or `text`; text prints `=== WARNINGS ===` when unvalidated) |
| `--output-file` | stdout | Path to save results |
| `--log-level` | `INFO` | Logging level (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`) |
| `--max-workers` | `5` | Parallel threads per wave |
| `--help` | — | Show all options |

### Run the API Server

```bash
python run_api_server.py [options]
```

| Option | Default | Description |
|--------|---------|-------------|
| `--host` | `127.0.0.1` | Bind host |
| `--port` | `8000` | Bind port |
| `--reload` | off | Auto-reload on code changes |

API endpoints:

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | API info |
| `GET` | `/versions` | Default version (`13d`) and metadata for all 5 pipelines (`default_model`, `validated_models`) |
| `POST` | `/calculate` | Submit async BCP calculation job (supports optional `version` and `model_name`) |
| `GET` | `/status/{job_id}` | Poll job status, governance `warnings`, and result |
| `GET` | `/docs` | Swagger UI |

### Run Tests

```bash
pytest                                    # all tests with coverage
pytest tests/unit/                        # unit tests only
pytest tests/integration/                 # integration tests only
pytest tests/unit/test_bcp_calculator.py  # specific test file
pytest -k "test_bcp_13d"                  # by name pattern
```

Coverage config is in `.coveragerc` (source: `src`, omits `llm_providers.py` and `tests/`).
Pytest config is in `pyproject.toml` (`testpaths`, `addopts = --cov=src --cov-report=term-missing`).

### Run Provider Comparisons

```bash
python run_comparison.py --stories-dir tests/data --output-dir tests/results --format excel
```

### Run the MCP Server

```bash
python run_mcp.py                         # stdio transport
python run_mcp_http_server.py --host 0.0.0.0 --port 51617  # Streamable HTTP transport (/mcp)
```

Both MCP servers expose `list_bcp_versions` and `calculate_bcp` (supporting `version` and `model_name`, plus per-call credential overrides on HTTP). Both validate `version` synchronously, run calculations off the asyncio event loop via `asyncio.to_thread`, and perform **zero `os.environ` mutation** for concurrency safety.

### Python SDK

`BCPClient(log_level="INFO", provider="openai", version=None, model_name=None)` supports `list_versions()`, `calculate(..., version=...)`, `calculate_file(..., version=...)`, `batch_calculate(..., version=...)`, `compare_providers(...)`, and `compare_versions(story_content, versions=...)`.

### Code Formatting and Linting

```bash
black .                                   # format (line-length 100)
isort .                                   # sort imports (black profile)
mypy src/                                 # type check (python 3.10, strict)
```

## Architecture

### Multi-Version Declarative Pipelines (`src/bcp/pipelines.py`)

`BCPCalculator` is a declarative DAG/wave orchestrator driven by `PIPELINES` in `src/bcp/pipelines.py`. All 5 supported versions resolve via `resolve_pipeline(version)` with precedence **arg > `BCP_VERSION` > `13d`**:

| Version | Pipeline ID | Cells | Maturity | Default Model | Validated Models |
|---------|-------------|-------|----------|---------------|------------------|
| `13d` (default) | `bcp-calculator-13dimensions-v2` | 14 | Yes | `gpt-6-luna` | `gpt-6-luna`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `amazon.nova-lite` |
| `simplified-v2` | `bcp-calculator-simplified-v2` | 5 | Yes | `mistral-small-2503` | `mistral-small-2503` (reference) |
| `simplified-v1` | `bcp-calculator-simplified-v1` | 6 | Yes | `gpt-4o-mini` | `gpt-4o-mini` (reference) |
| `independent` | `bcp-calculator-independent-v1` | 6 | Yes | `gpt-4o-mini` | `gpt-4o-mini` (reference) |
| `fp-snap` | `bcp-calculator-snap-v1` | 2 | No | `gpt-4o-mini` | `gpt-4o-mini` (reference) |

### Default `13d` Pipeline (14 cells, 3 waves)

```
Wave 1 (parallel, ThreadPoolExecutor):
  ├── 10 functional dimension cells (D1–D10)
  └── 1 NFR cell (D11–D13 combined)

Wave 2 (depends on Wave 1 functional scores):
  └── Functional Aggregator (sums D1–D10)

Wave 3 (depends on Waves 1–2):
  ├── Complexity Maturity Score (CMS, 0–5)
  └── INVEST Maturity Score (IMS, 0–5)

Total BCP = functional_aggregator.score + nfr_scoring.score
```

Maturity scores (CMS, IMS) are complementary — not included in BCP total.

### 13 Dimensions

**Functional (D1–D10):**

| ID | Name | Cell name |
|----|------|-----------|
| D1 | Business Rules | `functional_business_rules` |
| D2 | Interface Elements | `functional_interface_elements` |
| D3 | Boundaries | `functional_boundaries` |
| D4 | Roles & Permissions | `functional_roles_permissions` |
| D5 | Solution Variabilities | `functional_solution_variabilities` |
| D6 | Domain Entities | `functional_domain_entities` |
| D7 | New Domain Entities | `functional_new_domain_entities` |
| D8 | Background Processes | `functional_background_processes` |
| D9 | Notifications | `functional_notifications` |
| D10 | Audits | `functional_audits` |

**NFR (D11–D13):**

| ID | Name | Cell name |
|----|------|-----------|
| D11 | Quality Attributes | `nfr_scoring` (combined) |
| D12 | Security & Compliance | `nfr_scoring` (combined) |
| D13 | UX & Accessibility | `nfr_scoring` (combined) |

### Scoring

Scores are computed by `FormulaEvaluator` — a safe AST-based expression evaluator that interprets per-dimension formulas (e.g., `sum(scores_extracted)`, `ceil(count(static_elements)/5)*static_weight`). This replaces hardcoded Python `match/case` logic. Formulas are defined in `FUNCTIONAL_DIMENSIONS` and `NFR_DIMENSIONS` lists in `bcp_calculator.py`.

### API Server (async job model)

The HTTP API uses an async job model — jobs are stored in an in-memory dict (lost on server restart):

1. `GET /versions` → discover default version (`13d`) and all 5 pipelines with `default_model` and `validated_models`
2. `POST /calculate` with `{"content": "# Story Title\n\n...", "provider": "openai", "version": "13d", "model_name": "gpt-6-luna"}` → returns `{"job_id": "..."}`
3. `GET /status/{job_id}` → poll until `status` is `completed` or `failed`; includes top-level `warnings` and `result`
4. Job states: `pending` → `processing` → `completed` (or `failed`)

### Result Structure

`BCPCalculator.calculate_bcp()` returns:

```python
{
    "story_name": str,           # first line of story content
    "version": str,              # canonical version (e.g., "13d", "fp-snap")
    "pipeline_id": str,          # e.g., "bcp-calculator-13dimensions-v2"
    "model": str,                # resolved model identifier
    "model_validated": bool,     # True only if model is approved & temperature == 0
    "warnings": list[str],       # non-blocking governance warnings
    "total_bcp": int|float,      # pipeline score_formula result
    "breakdown": {               # dimension keys for the active pipeline
        "business_rules": int, "interface_elements": int, ...
        "nfr": int,
    },
    "maturity": {                # 2 keys (or {} for fp-snap)
        "complexity": int,       # CMS score
        "invest": int,           # IMS score
    },
    "cells": {                   # ordered entries keyed by cell name
        "functional_business_rules": {"score": int, "raw_output": {...}},
        ...
    },
}
```

## Claude Code Skills

### bcp-calculator-13d (Alpha)

Calls the **local API server** to calculate BCP 13 dimensions. Requires `run_api_server.py` running on `http://127.0.0.1:8000`. No auth token needed.

```
skills/bcp-calculator-13d/
├── SKILL.md                         # Agent instructions
└── scripts/bcp_calculate_13d.py     # API client (stdlib only)
```

The script submits stories via `POST /calculate` with `"version": "13d"` explicitly set, polls `GET /status/{job_id}`, parses results (including `model`, `model_validated`, and `warnings`), and retries failed cells up to 2 more times.

> **⚠️ Alpha Testing:** Scoring results may vary between runs.

### bcp-story-writing-coach

Rewrites existing stories using the 13 BCP dimension rules as a writing guide. Does **not** calculate BCP — improves writing quality via a gap-driven questionnaire. No API server needed.

```
skills/bcp-story-writing-coach/
├── SKILL.md                         # Agent instructions
└── rules/                           # 13 dimension rule files (D1–D13)
```

**Key principle:** No invention — every change must be traceable to explicit content, implicit deduction, or user responses.

## Code Conventions

### Style

- **Formatter:** black, line-length 100
- **Imports:** isort, black profile, line-length 100
- **Types:** mypy strict mode (python 3.10) — `warn_return_any`, `warn_unused_configs`, `disallow_untyped_defs`, `disallow_incomplete_defs`
- Follow PEP 8

### Patterns

- Prompt templates are 36 `.md` files under `src/bcp/prompts/` across 5 pipelines (`thirteen/`, `bcp-simplified-v2/`, `bcp-simplified/`, `bcp-independent/`, `fp-snap/`) plus `thirteen/overrides/gpt-6-luna/` — loaded by `PromptHandler` with Jinja2 variable binding (`{{story.key}}`, `{{story.summary}}`, `{{story.description}}`) and automatic model-specific override lookup
- Scoring formulas are data-driven (defined in `FUNCTIONAL_DIMENSIONS` / `NFR_DIMENSIONS` lists), evaluated by `FormulaEvaluator` — not hardcoded
- LLM calls go through provider abstraction (`SimpleLLMProvider` is default — httpx-based, omits auth header for placeholder keys to avoid gateway hangs)
- Wave 1 parallelism via `ThreadPoolExecutor` — control with `--max-workers`
- API server uses in-memory job storage (not a database)
- Tests: `conftest.py` adds `src/` to `sys.path` so imports work without package install

### Commit Messages

Follow conventional commits:

```
feat: add new dimension scoring formula
fix: correct NFR scoring for edge case
refactor: extract provider selection logic
test: add unit tests for formula evaluator
docs: update skill usage guide
chore: bump dependencies
```

## Testing

### Test Structure

| Location | Purpose |
|----------|---------|
| `tests/unit/` | Unit tests (calculator, formula evaluator, providers, prompt handler, formatters) |
| `tests/integration/` | Integration tests (API server, MCP stdio & HTTP servers) |
| `tests/test_bcp_calculator.py` | Calculator tests |
| `tests/test_providers.py` | Provider tests |
| `tests/test_sdk.py` | SDK tests |
| `tests/data/` | 15 sample stories (`story1.md`–`story15.md`) |

### Running Tests

```bash
pytest                                     # all tests + coverage
pytest tests/unit/ --tb=short              # unit tests, short tracebacks
pytest -k "test_bcp_13d" -v                # by name, verbose
pytest --cov=src --cov-report=html         # HTML coverage report
```

Coverage is configured in `.coveragerc` and `pyproject.toml`. Coverage source is `src/`, omitting `llm_providers.py` and test files.

## Important Notes

- **Never commit `.env`** — it contains API keys. Use `.env.*.example` files as templates.
- **The API server stores jobs in memory** — restarting the server loses all pending/completed jobs.
- **Wave 1 runs 11 cells in parallel** — use `--max-workers` to control thread pool size (default: 5).
- **Maturity scores (CMS, IMS) are not part of BCP total** — they are complementary evaluations.
- **`SimpleLLMProvider` is the default provider** — it uses httpx directly instead of the openai SDK, which avoids compatibility issues with local gateways that hang when receiving `Authorization` headers with placeholder tokens.
- **The bcp-calculator-13d skill is in alpha** — scoring results may vary between runs.
- **Prompt templates support automatic model-specific overrides** — see `src/bcp/prompts/thirteen/overrides/gpt-6-luna/` (resolved automatically for `gpt-6-luna` and provider-qualified names like `openai/gpt-6-luna`).
- **1:1 upstream prompt mirror (`src/bcp/prompts/`)** — all 36 `.md` files mirror `flow-tenant-aims-complexity-calculator/src/main/resources/prompts/` via `rsync --delete` (33 active `CellSpec.prompt` templates + 1 model override + 2 unreferenced legacy upstream files: `thirteen/functional/business-rules-version-score-5.md` and `thirteen/functional-scoring.md`). Those 2 legacy files are never loaded at runtime because `src/bcp/pipelines.py` binds explicit template paths rather than globs.
- **API payload limit and bounded job store** — `POST /calculate` enforces `1 <= len(content) <= 50_000`, and in-memory `jobs` uses thread-safe bounded eviction (`BCP_MAX_JOBS`, default `500`, evicting oldest completed/failed jobs first).
- **MCP servers never mutate `os.environ`** — `run_mcp.py` and `run_mcp_http_server.py` forward per-call overrides directly to `BCPCalculator` inside `asyncio.to_thread` for concurrency safety.

## Integration Options

| Option | Entry point | Docs |
|--------|------------|------|
| CLI | `run_cli.py` | [cli_usage.md](docs/usage/cli_usage.md) |
| HTTP API | `run_api_server.py` | [http_api_usage.md](docs/usage/http_api_usage.md) |
| MCP (stdio) | `run_mcp.py` | [mcp_usage.md](docs/usage/mcp_usage.md) |
| MCP (HTTP) | `run_mcp_http_server.py` | [mcp_usage.md](docs/usage/mcp_usage.md) |
| Python SDK | `from src.sdk import BCPClient` | [sdk_usage.md](docs/usage/sdk_usage.md) |
| Skill (13D) | `skills/bcp-calculator-13d/` | [skill_usage.md](docs/usage/skill_usage.md) |
| Skill (Coach) | `skills/bcp-story-writing-coach/` | [SKILL.md](skills/bcp-story-writing-coach/SKILL.md) |
| Troubleshooting | — | [troubleshooting.md](docs/usage/troubleshooting.md) |

## Troubleshooting — read this first

When a user reports a setup, network, or provider error in this project — `pip install`
failures, SSL/certificate errors, HTTP 302 redirects to sign-in pages, authentication failures,
or "my `.env` change did nothing" — read
[`docs/usage/troubleshooting.md`](docs/usage/troubleshooting.md) **before** debugging from
scratch. It maps each known error to its verified root cause and fix (Python version, corporate
VPN TLS inspection, missing Flow credentials, stale environment/jobs). If the reported error is
not covered there, debug it, then add a section for it so the next occurrence is diagnosed in
seconds.

## Pitfalls to Avoid

1. **Don't edit `.env` files** — they are gitignored and contain secrets. Edit `.env.*.example` templates instead.
2. **Don't use `ddl-auto` or database migrations** — this project has no database. The API server uses in-memory storage.
3. **Don't hardcode scoring logic** — use `FormulaEvaluator` with formulas defined in `FUNCTIONAL_DIMENSIONS` / `NFR_DIMENSIONS`.
4. **Don't call `flow.ciandt.com` from the skill** — the bcp-calculator-13d skill calls the **local API server** (`http://127.0.0.1:8000`), not the remote Flow API.
5. **Don't forget to start the API server** before using the bcp-calculator-13d skill: `python run_api_server.py`.
6. **Don't add pip packages to the skill scripts** — `bcp_calculate_13d.py` uses Python stdlib only.
7. **Don't change prompt template variable syntax** — templates use Jinja2 `{{variable}}` format, loaded by `PromptHandler`.
8. **Don't skip `conftest.py`** — it adds `src/` to `sys.path` so test imports work without `pip install -e .`.
