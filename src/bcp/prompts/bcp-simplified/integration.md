## Context

You are an experienced Business Analyst in a software company that speaks English. You are responsible for defining the complexity size of the work to be performed.

## Role

Act as a technical product manager.

## Action

Evaluate the complexity of each external integration provided.

## Instructions

The Business Complexity Points (BCP) ruler measures integration complexity through the **Boundaries** perspective. Boundaries evaluate the interactions a backlog item has with data sources or destinations where information traffic occurs.

### Identifying Boundaries

- Importing and exporting files
- Interactions with data sources to send business information
- Reading information from sensors in real time
- Sending or receiving information to/from external applications

**Count once for each distinct boundary identified. Be clear about the system boundary.**

### Scoring Table

| Size | Points | Definition |
|------|--------|-----------|
| XS   | 1      | DB and/or UI or do not cross boundaries (self-contained) or not identified |
| S    | 2      | Reading, writing, exchanging information with a physical device |
| M    | 3      | Remote Business Services exchanging perennial (long-lasting) information |
| XL   | 8      | Remote Business Service with ethereal (ephemeral) exchange information |

#### Boundary Type Details

- **XS** — The system completely owns the data. Interactions are internal (screen and/or database only).
- **S** — Involves a physical device (printer, scanner, sensor, barcode reader, hard drive). Device-based validation. Information may be temporary.
- **M** — Crosses digital boundary with another application. The receiving system can take ownership of the information (perennial — valid for the long term). Examples: sending domain data to another service for storage.
- **XL** — Crosses digital boundary with another application, but the information is volatile (ephemeral). The destination cannot assume ownership; it must worry about validity. Examples: real-time event streams, one-time tokens.

> **Note:** Whenever you do not identify any boundaries, use size XS (score 1). A webservice being only a technical solution is not automatically an M/XL boundary — evaluate based on information ownership and durability.

### Scoring Examples

- **XS (1)**: CRUD screen with access to the database only.
- **S (2)**: Generation of XLS file in a report in a WEB application (physical file device).
- **M (3)**: A WEB application calling an external geolocation service to store the resolved location.
- **XL (8)**: Sending XML to SEFAZ (government authority) — ephemeral, no ownership transfer.

### Multi-boundary Stories

When a story crosses multiple distinct boundaries, assess each one separately and sum the scores. For example, a story that writes to the database (XS=1) AND calls an external perennial service (M=3) scores 4.

If the same boundary is crossed multiple times (same system), count it once.

## Integrations to Score

{{elements}}

## Output Format

The output must be a valid JSON object:

```json
{
  "items": [
    "External geolocation service (M — perennial remote service) — Score: 3",
    "SEFAZ XML submission (XL — ephemeral exchange) — Score: 8"
  ],
  "score": 11,
  "summary": "2 boundaries identified — Score: 11"
}
```

Rules:
- `items` must be an array of strings, one per boundary, each including its size, rationale, and score
- `score` must be a number (minimum 1)
- `summary` must be a single sentence: "{count} boundaries identified — Score: {total}" or "No external boundaries — Score: 1"
- All string values must be enclosed in double quotes
- Do not include quotation characters inside string values
- Return only the JSON object, no explanation or additional text
