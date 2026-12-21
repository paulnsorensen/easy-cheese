# GitHub Spec Kit spec template

GitHub's Spec Kit repository file `templates/spec-template.md` (default branch `main`, fetched 2026-12-20), last verified 2026-12-20, supports the claim that Spec Kit feature specs pair Given/When/Then acceptance scenarios with numbered "System MUST" functional requirements.
Canonical source: [GitHub Spec Kit spec template](https://github.com/github/spec-kit/blob/main/templates/spec-template.md)

## Acceptance scenarios in the Spec Kit template

The Spec Kit template's "User Scenarios & Testing" section is mandatory (source L11). It asks for prioritized user stories, and each story must be independently testable (L13-24). Each story lists its acceptance scenarios in this form (L34-37):

```text
1. **Given** [initial state], **When** [action], **Then** [expected outcome]
```

## Functional requirements in the Spec Kit template

The Spec Kit template writes functional requirements as numbered "System MUST" statements, for example `FR-001: System MUST [specific capability]` (L88-94). An unclear requirement carries a `[NEEDS CLARIFICATION: ...]` marker (L96-99).

## Limits of the Spec Kit template evidence

- The file is a Markdown template, not an executed Gherkin file. Nothing in it runs the scenarios.
- It uses no EARS keywords, and it does not map requirements to scenarios.
- The default-branch file can change without a release.

Used by: [behavioral-acceptance-ears-loops](../research/behavioral-acceptance-ears-loops.md).

_Source: https://github.com/github/spec-kit/blob/main/templates/spec-template.md · Updated: 2026-12-20_
