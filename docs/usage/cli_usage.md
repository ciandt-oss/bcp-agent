# CLI Usage Guide for BCP Calculator

This guide explains how to use the BCP Calculator as a command-line tool.

## Prerequisites

Before using the CLI, make sure you have:

1. Installed all dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Set up your environment variables:
   ```bash
   cp .env.flow.example .env
   ```
   Then edit the `.env` file to add your API keys for the providers you want to use.

## Basic Usage

The basic syntax for using the BCP Calculator CLI is:

```bash
python run_cli.py <story_file> [OPTIONS]
```

Where:
- `<story_file>` is the path to the markdown file containing your user story (optional when using `--list-versions`)

## Options

The CLI supports the following options:

| Option | Description | Default |
|--------|-------------|---------|
| `--version` | BCP calculation version (`13d`, `simplified-v2`, `simplified-v1`, `independent`, `fp-snap`, or alias) | `BCP_VERSION` env or `13d` |
| `--list-versions` | List all supported BCP versions, default models, and validated models, then exit | off |
| `--model` | Override the LLM model name for this run | Provider default |
| `--provider` | LLM provider to use (`openai`, `claude`, `flow-openai`, `bedrock`, `openrouter`, `huggingface`) | `openai` |
| `--format` | Output format (`text` or `json`) | `json` |
| `--output-file` | Path to save the output results | None (print to stdout) |
| `--max-workers` | Maximum parallel threads per wave | `5` |
| `--log-level` | Logging level (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`) | `INFO` |

## BCP Versions & Precedence

The calculator supports 5 BCP pipeline versions. Version selection follows strict precedence:

**`--version` CLI argument > `BCP_VERSION` environment variable > `13d` (default)**

| Version | Pipeline ID | Cells | Maturity | Default / Reference Model | Validated Models (`temperature=0`) |
|---------|-------------|-------|----------|---------------------------|------------------------------------|
| `13d` (default) | `bcp-calculator-13dimensions-v2` | 14 | Yes (CMS, IMS) | `gpt-6-luna` | `gpt-6-luna`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `amazon.nova-lite` |
| `simplified-v2` | `bcp-calculator-simplified-v2` | 5 | Yes (CMS, IMS) | `mistral-small-2503` | `mistral-small-2503` (calibrated reference) |
| `simplified-v1` | `bcp-calculator-simplified-v1` | 6 | Yes (CMS, IMS) | `gpt-4o-mini` | `gpt-4o-mini` (calibrated reference) |
| `independent` | `bcp-calculator-independent-v1` | 6 | Yes (CMS, IMS) | `gpt-4o-mini` | `gpt-4o-mini` (calibrated reference) |
| `fp-snap` | `bcp-calculator-snap-v1` | 2 | No | `gpt-4o-mini` | `gpt-4o-mini` (calibrated reference) |

## Model Governance & Warnings

- **Automatic prompt overrides**: When running `13d` with `gpt-6-luna` (including provider-qualified names like `openai/gpt-6-luna`), `PromptHandler` automatically resolves `src/bcp/prompts/thirteen/overrides/gpt-6-luna/` templates.
- **Non-blocking governance warnings**: Running any model outside the approved list for the chosen version — or running with `temperature != 0` — **still executes**, sets `"model_validated": false`, populates `"warnings"` in the JSON output, logs a warning, and prints a `=== WARNINGS ===` block in text output indicating that the model is not validated and score variation (CV) may be high.

## Examples

### List Supported Versions

```bash
python run_cli.py --list-versions
```

### Basic Example (Default `13d` Version)

Process a user story with the default provider (`openai`) and default version (`13d`):

```bash
python run_cli.py tests/data/story1.md
```

### Select a Specific BCP Version and Model

```bash
python run_cli.py tests/data/story1.md --version simplified-v2 --model mistral-small-2503
python run_cli.py tests/data/story1.md --version fp-snap --model gpt-4o-mini
python run_cli.py tests/data/story1.md --version 13d --model gemini-3.5-flash-lite
```

### Using Different Providers

Process with OpenAI (explicitly):

```bash
python run_cli.py tests/data/story1.md --provider openai
```

Process with Claude:

```bash
python run_cli.py tests/data/story1.md --provider claude
```

### Saving Results

Save the results to a JSON file:

```bash
python run_cli.py tests/data/story1.md --output-file results.json
```

Save results in text format:

```bash
python run_cli.py tests/data/story1.md --format text --output-file results.txt
```

### Detailed Logging

Run with detailed debug logs:

```bash
python run_cli.py tests/data/story1.md --log-level DEBUG
```

### Complete Example

Process a story with Claude on `13d`, save as text with detailed logs:

```bash
python run_cli.py tests/data/story1.md --provider claude --version 13d --format text --output-file claude_results.txt --log-level DEBUG
```

## Understanding the Output

The output includes:

- **Version & Model Governance**: `version`, `pipeline_id`, `model`, `model_validated`, and `warnings`
- **BCP Total**: Pipeline total score (for `13d`: functional aggregator + NFR score)
- **Breakdown**: Individual dimension scores for the active version
- **Maturity**: Complexity Maturity Score (CMS) and INVEST Maturity Score (IMS) when supported by the version (`{}` for `fp-snap`)
- **Cells**: Detailed results from each pipeline cell

### Sample JSON Output

```json
{
  "story_name": "User Story: Add Payment Method",
  "version": "13d",
  "pipeline_id": "bcp-calculator-13dimensions-v2",
  "model": "gpt-6-luna",
  "model_validated": true,
  "warnings": [],
  "total_bcp": 28,
  "breakdown": {
    "business_rules": 7,
    "interface_elements": 5,
    "solution_variabilities": 1,
    "domain_entities": 2,
    "new_domain_entities": 0,
    "roles_permissions": 2,
    "boundaries": 3,
    "background_processes": 0,
    "notifications": 0,
    "audits": 0,
    "nfr": 8
  },
  "maturity": {
    "complexity": 3,
    "invest": 4
  },
  "cells": {
    "functional_business_rules": {"score": 7, "raw_output": {"summary": "3 rules identified"}},
    "functional_interface_elements": {"score": 5, "raw_output": {"summary": "3 static + 1 dynamic"}},
    "functional_solution_variabilities": {"score": 1, "raw_output": {"summary": "No variabilities"}},
    "functional_domain_entities": {"score": 2, "raw_output": {"summary": "3 entities"}},
    "functional_new_domain_entities": {"score": 0, "raw_output": {"summary": "No new entities"}},
    "functional_roles_permissions": {"score": 2, "raw_output": {"summary": "Basic permissions"}},
    "functional_boundaries": {"score": 3, "raw_output": {"summary": "1 boundary: Payment gateway"}},
    "functional_background_processes": {"score": 0, "raw_output": {"summary": "No background processes"}},
    "functional_notifications": {"score": 0, "raw_output": {"summary": "No notifications"}},
    "functional_audits": {"score": 0, "raw_output": {"summary": "No audits"}},
    "nfr_scoring": {"score": 8, "raw_output": {"summary": "Security L=5, Quality M=3"}},
    "functional_aggregator": {"score": 20, "raw_output": {"summary": "10 dimensions consolidated"}},
    "complexity_maturity": {"score": 3, "raw_output": {"classification": "Meets Basic Standards"}},
    "invest_maturity": {"score": 4, "raw_output": {"classification": "Demonstrates Good Maturity"}}
  }
}
```

### Sample Text Output

When an unvalidated model is used, the text formatter includes a `=== WARNINGS ===` section:

```
=== BCP RESULTS (13d) ===
Story: User Story: Add Payment Method
Pipeline: bcp-calculator-13dimensions-v2
Model: claude-sonnet-4-6 (validated=False)

=== WARNINGS ===
  - Model 'claude-sonnet-4-6' is not validated for BCP version '13d' (bcp-calculator-13dimensions-v2). Score variation (CV) may be high. Approved validated models: gpt-6-luna, gemini-3.5-flash-lite, gemini-3.1-flash-lite, amazon.nova-lite.

=== DIMENSION BREAKDOWN ===
  business_rules: 7
  interface_elements: 5
  solution_variabilities: 1
  domain_entities: 2
  new_domain_entities: 0
  roles_permissions: 2
  boundaries: 3
  background_processes: 0
  notifications: 0
  audits: 0
  nfr: 8

=== MATURITY ===
  Complexity Maturity: 3
  INVEST Maturity: 4

=== CELL DETAILS ===
  functional_business_rules: score=7
  functional_interface_elements: score=5
  functional_solution_variabilities: score=1
  functional_domain_entities: score=2
  functional_new_domain_entities: score=0
  functional_roles_permissions: score=2
  functional_boundaries: score=3
  functional_background_processes: score=0
  functional_notifications: score=0
  functional_audits: score=0
  nfr_scoring: score=8
  functional_aggregator: score=20
  complexity_maturity: score=3
  invest_maturity: score=4

=== TOTAL BCP ===
  Total: 28
```

## Troubleshooting

### Common Issues

1. **API Key Issues**:
   - Ensure the appropriate API keys are properly set in `.env`
   - Check that you have access to the LLM provider you're trying to use

2. **Unsupported Version Errors**:
   - Run `python run_cli.py --list-versions` to verify supported version names and aliases

3. **File Path Errors**:
   - Use absolute paths if experiencing issues with relative paths
   - Ensure the story file exists and has the correct permissions

4. **Provider Issues**:
   - If a provider is not working, try switching to a different provider
   - Check the API key and network connection
