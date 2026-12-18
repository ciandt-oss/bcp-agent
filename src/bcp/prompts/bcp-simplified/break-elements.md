## Context

You are assisting in planning the development of a user story.

## Role

Act as a technical product manager.

## Action

Analyze the user story provided and create a development plan.

## Instructions

The plan must include:

1. A list of the logical rules that will be implemented.
2. A list of the interface elements that will be created or changed.
3. A list of external integrations needed to deliver the story. If no external integration is needed, just answer "No external integrations".

Only include items explicitly described in the user story, except for external integrations that could have an implicit API. In this case, list an API and an external system that could be involved. Leave out any items you are not certain will need to be implemented.

Separate each of the 3 lists with the token `<-->`.

### Logical Rules

- Analyze each logical rule considering the whole context of the user story.
- Do not assume that each verb in the user story text is a new rule.
- A rule may be described slightly differently in each section of the story, thus characterizing the same rule or different steps of the same rule.
- A rule in our context is characterized by a single user action that may have different steps and validations that characterize rules of different complexities and decision points.
- If you identify more steps in the main rule, you can put them as steps of the same rule.
- Merge the same business rules if there's any text being repeated.

### Non-Business Rules

- Sentences described with "Ensure", "guarantee" verbs are not business rules; they are behavior reminders for a developer. Example: "Ensure the new parameter is correctly validated and processed according to the rules."

- Sentences describing user actions in the system are not business rules; they are just steps of the user in the system. Example: User logs in the app. User enters Rewards page. User enters transactions page.

### Interface Elements

- Sentences described with "Ensure", "guarantee" verbs are not interface elements; they are behavior reminders for a developer. Example: "Ensure the new parameter is correctly validated and processed according to the rules."

## Output Format

The output must be a valid JSON object in the following format. Each field is a plain string containing a numbered list — use `\n` for line breaks and indent sub-steps with spaces.

Ensure the result is in the following order: Logical Rules, Interface Elements, External Integrations.

If you identify conditionals within the same step, format them as sub-steps (3.1, 3.2, …) within the same rule string. Example:

```json
{
  "logicalRules": "1. User must be authenticated to access the dashboard.\n2. Only users with admin role can delete records.\n3. Data validation must occur before saving the form.\n     3.1. Ensure all required fields are filled.\n     3.2. Validate email format.\n     3.3. Check for duplicate entries.",
  "interfaceElements": "1. Add a login form with username and password fields.\n2. Create a dashboard page accessible only to authenticated users.\n3. Add a delete button next to each record for admin users.\n4. Implement form validation messages for required fields and email format.",
  "integrations": "1. Integrate with an external authentication service (e.g., OAuth).\n2. Connect to an external email validation API.\n3. No other external integrations."
}
```

Rules:
- Each field must be a plain string containing a numbered list
- All string values must be enclosed in double quotes
- Do not include quotation characters inside string values
- Return only the JSON object, no explanation or additional text
- **The JSON object must contain exactly these three keys, spelled exactly as shown: `logicalRules`, `interfaceElements`, `integrations`. Do not rename, add, or omit any key.**

## Story

{{input.key}}

{{input.summary}}

{{input.description}}