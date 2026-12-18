# SDK Usage Guide for BCP Calculator

This guide explains how to use the BCP Calculator as a Python SDK.

## Prerequisites

Before using the SDK, make sure you have:

1. Installed the BCP Calculator package:
   ```bash
   # From the bcp-agent directory
   pip install -e .
   ```
   or
   ```bash
   pip install bcp-calculator
   ```

2. Set up your environment variables:
   ```bash
   cp .env.flow.example .env
   ```
   Then edit the `.env` file to add your API keys for the providers you want to use.

## Basic Usage

### Initialize the Client

```python
from src.sdk import BCPClient

# Initialize with default settings (provider="openai", version resolved via BCP_VERSION or "13d")
client = BCPClient()

# Or initialize with specific settings
client = BCPClient(
    log_level="INFO",          # Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
    provider="openai",         # openai, claude, flow-openai, bedrock, openrouter, huggingface
    version="13d",             # 13d, simplified-v2, simplified-v1, independent, fp-snap
    model_name="gpt-6-luna",   # Optional model override
)
```

Version precedence follows: **per-call `version` argument > client `version` > `BCP_VERSION` env var > `"13d"`**.

### Discover Supported Versions

```python
versions = client.list_versions()
for v in versions:
    print(f"{v['version']} ({v['pipeline_id']}) — default_model={v['default_model']}, validated={v['validated_models']}")
```

### Calculate BCP for a String

```python
story_content = """
# User Story: View Account Balance

As a bank customer, I want to view my account balance, so that I can keep track of my finances.

## Acceptance Criteria:
1. Customer can log in and see their account dashboard
2. Dashboard displays current balance for all accounts
3. Balance is updated in real-time when transactions occur
4. Customer can click on an account to view detailed transaction history
"""

# Calculate BCP (using client default version, or override per call)
results = client.calculate(story_content)
# Or override version for a single call:
fp_results = client.calculate(story_content, version="fp-snap")

# Access the results and model governance metadata
print(f"Version: {results['version']} ({results['pipeline_id']})")
print(f"Model: {results['model']} (validated={results['model_validated']})")
if results["warnings"]:
    print("Warnings:", results["warnings"])
print(f"Total BCP: {results['total_bcp']}")
print("Breakdown:")
for dimension, points in results["breakdown"].items():
    print(f"  {dimension}: {points}")
if results["maturity"]:
    print(f"Complexity Maturity: {results['maturity']['complexity']}/5")
    print(f"INVEST Maturity: {results['maturity']['invest']}/5")
```

### Calculate BCP for a File

```python
file_results = client.calculate_file("path/to/user_story.md")
print(f"Total BCP: {file_results['total_bcp']}")

# Override version for a specific file
v2_results = client.calculate_file("path/to/user_story.md", version="simplified-v2")
```

## Advanced Usage

### Compare BCP Versions

```python
version_comparison = client.compare_versions(
    story_content,
    versions=["13d", "simplified-v2", "fp-snap"],
)

print("\nVersion Comparison:")
for ver, result in version_comparison.items():
    print(f"{ver}: {result['total_bcp']} BCP (model_validated={result['model_validated']})")
```

### Batch Processing

```python
batch_results = client.batch_calculate(
    stories_dir="path/to/stories",
    output_path="path/to/results.json",  # Optional: save results to file
    file_pattern="*.md",                 # Optional: glob pattern for matching files
    version="13d",                       # Optional: override pipeline version
)

for filename, result in batch_results.items():
    print(f"\nFile: {filename}")
    print(f"Version: {result['version']} | Total BCP: {result['total_bcp']}")
```

### Provider Comparison

```python
comparison = client.compare_providers(
    story_content,
    providers=["openai", "claude"],
    version="13d",
)

print("\nProvider Comparison:")
for provider, result in comparison.items():
    print(f"{provider}: {result['total_bcp']} BCP (validated={result['model_validated']})")
```

## Model Governance & Prompt Overrides

- **Validated models for `13d` (`temperature=0`)**: `gpt-6-luna` (default, automatically applies `src/bcp/prompts/thirteen/overrides/gpt-6-luna/`), `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, and `amazon.nova-lite`.
- **Calibrated reference models for other versions**: `mistral-small-2503` (`simplified-v2`) and `gpt-4o-mini` (`simplified-v1`, `independent`, `fp-snap`).
- **Non-blocking warnings**: Running a model outside the approved list (or with `temperature != 0`) still completes normally, setting `result["model_validated"] = False` and returning warning strings in `result["warnings"]` advising that score variation (CV) may be high.

## Complete Example

```python
from src.sdk import BCPClient

client = BCPClient(provider="openai", version="13d", model_name="gpt-6-luna")

story = """
# User Story: View Account Balance

As a bank customer, I want to view my account balance, so that I can keep track of my finances.

## Acceptance Criteria:
1. Customer can log in and see their account dashboard
2. Dashboard displays current balance for all accounts
3. Balance is updated in real-time when transactions occur
4. Customer can click on an account to view detailed transaction history
"""

results = client.calculate(story)

print("=== CALCULATION RESULTS ===")
print(f"Version: {results['version']} | Model: {results['model']} (validated={results['model_validated']})")
print(f"Total BCP: {results['total_bcp']}")
print("Breakdown:")
for dimension, points in results["breakdown"].items():
    print(f"  {dimension}: {points}")
print(f"Complexity Maturity: {results['maturity']['complexity']}/5")
print(f"INVEST Maturity: {results['maturity']['invest']}/5")

print("\n=== VERSION COMPARISON ===")
version_cmp = client.compare_versions(story, versions=["13d", "simplified-v2", "fp-snap"])
for ver, result in version_cmp.items():
    print(f"{ver}: {result['total_bcp']} BCP")

print("\n=== PROVIDER COMPARISON ===")
comparison = client.compare_providers(story)
for provider, result in comparison.items():
    print(f"{provider}: {result['total_bcp']} BCP")

try:
    print("\n=== BATCH PROCESSING ===")
    batch_results = client.batch_calculate("tests/data", "batch_results.json")
    print(f"Processed {len(batch_results)} files")
except Exception as e:
    print(f"Batch processing failed: {str(e)}")
```

## SDK Reference

### `BCPClient` Class

#### Constructor

```python
BCPClient(
    log_level: str = "INFO",
    provider: str = "openai",
    version: Optional[str] = None,
    model_name: Optional[str] = None,
)
```

- `log_level`: Logging level (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`)
- `provider`: LLM provider (`openai`, `claude`, `flow-openai`, `bedrock`, `openrouter`, `huggingface`)
- `version`: Optional default BCP version (`13d`, `simplified-v2`, `simplified-v1`, `independent`, `fp-snap`). Defaults to `BCP_VERSION` env var or `"13d"`.
- `model_name`: Optional model identifier override.

#### Methods

##### `list_versions`

```python
list_versions() -> List[Dict[str, Any]]
```

Return metadata dictionaries for all 5 supported BCP versions (`version`, `pipeline_id`, `name`, `aliases`, `cell_count`, `has_maturity`, `default_model`, `validated_models`, `description`).

##### `calculate`

```python
calculate(story_content: str, version: Optional[str] = None) -> Dict[str, Any]
```

Calculate BCP for a user story string. Returns a dictionary containing `story_name`, `version`, `pipeline_id`, `model`, `model_validated`, `warnings`, `total_bcp`, `breakdown`, `maturity`, and `cells`.

##### `calculate_file`

```python
calculate_file(file_path: Union[str, Path], version: Optional[str] = None) -> Dict[str, Any]
```

Calculate BCP for a user story file. Raises `FileNotFoundError` if the file does not exist.

##### `batch_calculate`

```python
batch_calculate(
    stories_dir: Union[str, Path],
    output_path: Optional[Union[str, Path]] = None,
    file_pattern: str = "*.md",
    version: Optional[str] = None,
) -> Dict[str, Dict[str, Any]]
```

Calculate BCP for multiple user story files in a directory. Raises `NotADirectoryError` if the directory does not exist.

##### `compare_providers`

```python
compare_providers(
    story_content: str,
    providers: Optional[List[str]] = None,
    version: Optional[str] = None,
) -> Dict[str, Dict[str, Any]]
```

Compare BCP calculations between different providers (defaults to `["openai", "claude"]`).

##### `compare_versions`

```python
compare_versions(
    story_content: str,
    versions: Optional[List[str]] = None,
) -> Dict[str, Dict[str, Any]]
```

Compare BCP calculations across multiple pipeline versions (defaults to all 5 supported versions).

## Troubleshooting

### Common Issues

1. **Package Installation Issues**:
   - Ensure you are using Python 3.10 or higher
   - Verify all dependencies are installed correctly

2. **Unsupported Version (`ValueError`)**:
   - Call `client.list_versions()` to inspect supported version names and aliases

3. **API Key Issues**:
   - Ensure the appropriate API keys are properly set in `.env`
   - Check that you have access to the LLM provider you're trying to use

4. **File Path Issues**:
   - Use absolute paths if experiencing issues with relative paths
   - Ensure files and directories exist and have the correct permissions
