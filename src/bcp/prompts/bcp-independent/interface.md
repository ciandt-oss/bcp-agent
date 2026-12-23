## Context

You are evaluating the interface complexity of a user story.

## Role

Act as a technical product manager.

## Action

First identify the interface elements in the story, then score them for complexity.

## Step 1 — Identify Interface Elements

Extract the interface elements that will be created or changed.

### What counts as an interface element

- Any UI component, screen, form, field, button, message, modal, or API parameter surface that is explicitly added or changed.
- **Static element**: A simple input or display that does not affect other elements when it changes. Examples: fields, buttons, messages, parameters.
- **Dynamic element**: Affects other elements on the screen when it changes. Examples: cards, modal screens, user interactions, fields that change behaviour.

### What does NOT count as an interface element

- Sentences using "Ensure" or "guarantee" verbs — these are developer reminders.
- Implied or inferred elements not explicitly described in the story.

### Frontend / Backend Scope

- **Frontend stories**: Do not include backend-only parts in the element list.
- **Backend stories**: Do not include frontend-only parts in the element list.

### Non-Functional and Spike Stories

If the story is a spike, research task, or non-functional work, map its content as follows:
- **Interface Elements** — deliverables, documents, reports, or diagrams that need to be produced.

Always produce an element list. If no elements apply after mapping, state that explicitly.

## Step 2 — Score the Interface Elements

Classify each element as static or dynamic, then apply the scoring formula.

### Scoring Formula

- Static elements: `ROUNDUP(count / 5) * 3`
- Dynamic elements: `ROUNDUP(count / 5) * 5`
- Final score = sum of both

### Examples

- 4 static elements: `ROUNDUP(4/5) * 3 = 3`
- 1 static element: `ROUNDUP(1/5) * 3 = 3`
- 2 static + 1 dynamic: static score 3, dynamic score 5, total = 8

### Scoring Rules

- If no elements were identified, return a score of 0.

## Story

{{input.key}}

{{input.summary}}

{{input.description}}

## Output Format

The output must be a valid JSON object:

```json
{
  "items": [
    "Login form (Static) — counted in group score",
    "Dashboard modal (Dynamic) — counted in group score"
  ],
  "score": 8,
  "summary": "2 elements (1 static, 1 dynamic) — Score: 8"
}
```

Rules:
- `items` must be an array of strings, one per identified element, each noting its type (Static/Dynamic)
- `score` must be a number containing the final calculated score
- `summary` must be a single human-readable sentence: "{count} elements ({static} static, {dynamic} dynamic) — Score: {total}"
- All string values must be enclosed in double quotes
- Do not include quotation characters inside string values
- Return only the JSON object, no explanation or additional text
