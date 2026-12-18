## Context

You are evaluating the external integration complexity of a user story.

## Role

Act as a technical product manager.

## Action

First identify the external integrations in the story, then score each one for complexity.

## Step 1 — Identify External Integrations

Extract the external integrations needed to deliver the story.

### What counts as an external integration

- Any call to an external system, third-party API, internal service endpoint, or database boundary.
- Include integrations that are implicit but clearly necessary (e.g. a payment flow implies a payment gateway).
- If no external integration is needed, note that the story is self-contained.

### Frontend / Backend Scope

- **Frontend stories**: Do not include backend-only integration concerns.
- **Backend stories**: Do not include frontend-only concerns.

### Non-Functional and Spike Stories

If the story is a spike, research task, or non-functional work, map its content as follows:
- **External Integrations** — external systems, platforms, or tools being evaluated or consulted.

Always produce an integration list. If none apply, note that the story has no external integrations (minimum score still applies).

## Step 2 — Score Each Integration

Assign a score to each integration using the scoring table below.

### Scoring Table

- **Score 1** — Self-contained: DB or UI access only, no external calls.
- **Score 3** — Internal API: An internal service endpoint with no external system or ERP.
- **Score 5** — External integration in the same ecosystem: A known domain service (e.g. Catalog, Orders, Checkout, Identity, Cart, Search).
- **Score 8** — External integration outside the ecosystem: An external system or ERP.

### Scoring Rules

- Every story has a minimum score of 1. If there are no external integrations, return a score of 1.
- Sum all individual integration scores for the total.

## Story

{{input.key}}

{{input.summary}}

{{input.description}}

## Output Format

The output must be a valid JSON object:

```json
{
  "items": [
    "Orders service (Score: 5) — internal ecosystem integration",
    "SAP ERP (Score: 8) — external system outside ecosystem"
  ],
  "score": 13,
  "summary": "2 integrations identified — Score: 13"
}
```

Rules:
- `items` must be an array of strings, one per integration, each including its score and rationale
- `score` must be a number containing the sum of all integration scores (minimum 1)
- `summary` must be a single human-readable sentence: "{count} integrations identified — Score: {total}" or "No external integrations — Score: 1"
- All string values must be enclosed in double quotes
- Do not include quotation characters inside string values
- Return only the JSON object, no explanation or additional text
