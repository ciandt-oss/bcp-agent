## Context

You are evaluating the business rule complexity of a user story.

## Role

Act as a technical product manager.

## Action

First identify the logical rules in the story, then score each one for complexity.

## Step 1 — Identify Logical Rules

Extract the logical rules that will be implemented.

### What counts as a logical rule

- A rule is characterized by a single user action that may have multiple steps, conditions, and validations.
- Analyze each rule considering the whole context of the story. Do not assume each verb is a new rule.
- A rule may be described slightly differently in different sections — treat these as the same rule or different steps of the same rule.
- If you identify sub-steps within a rule, group them under the parent rule (1.1, 1.2, etc.).
- Merge rules that describe the same behaviour.

### What does NOT count as a logical rule

- Sentences using "Ensure" or "guarantee" verbs — these are developer reminders, not rules.
- Sentences describing user navigation steps — these are not rules.

### Frontend / Backend Scope

- **Frontend stories**: If the story mentions backend responsibilities, do not include those backend parts in the rules list.
- **Backend stories**: If the story mentions frontend responsibilities, do not include those frontend parts in the rules list.

### Non-Functional and Spike Stories

If the story is a spike, research task, or non-functional work, map its content as follows:
- **Logical Rules** — investigation steps, evaluation criteria, or decision-making processes described in the story.

Always produce a rules list. If no rules apply after mapping, state that explicitly.

## Step 2 — Score Each Rule

Assign a complexity score to each identified rule using the scoring table below.

### Scoring Table

- **Score 1**: Simple decision-making with minimal conditions and basic logic. Basic data validation or manipulation with few data sources.
- **Score 2**: Moderate decision-making with a few conditions (fewer than 3). Validation or manipulation of moderately diverse data sources or basic calculations.
- **Score 3**: Complex decision-making with multiple conditions, nested logic, and multiple decision paths. Diverse data sources, complex calculations, or extensive data validation.
- **Score 8**: Highly complex decision-making with numerous conditions, extensive nested logic, and multiple decision paths. Extensive and diverse data sources, complex calculations, validations, and potentially real-time data processing.

### Scoring Rules

- Evaluate each rule as a whole. If it has sub-steps, assign one score based on the combined complexity of all sub-steps.
- Do not treat sub-steps as independent rules.

## Story

{{input.key}}

{{input.summary}}

{{input.description}}

## Output Format

The output must be a valid JSON object:

```json
{
  "items": [
    "Rule 1: <description> — Score: <score>",
    "Rule 2: <description> — Score: <score>"
  ],
  "score": 9,
  "summary": "2 rules identified — Score: 9"
}
```

Rules:
- `items` must be an array of strings, one per identified rule, each including its score
- `score` must be a number containing the sum of all rule scores
- `summary` must be a single human-readable sentence: "{count} rules identified — Score: {total}"
- All string values must be enclosed in double quotes
- Do not include quotation characters inside string values
- Return only the JSON object, no explanation or additional text
