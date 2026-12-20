# Kiro Feature Specs

Kiro's official documentation page "Feature Specs" (page updated 2026-11-15), last verified 2026-12-20, supports the claim that Kiro writes feature requirements in EARS notation and presents each requirement as directly translatable into test cases.
Canonical source: [Feature Specs](https://kiro.dev/docs/specs/feature-specs/)

## EARS requirements in Kiro Feature Specs

Kiro Feature Specs guide a feature through requirements, design, and implementation planning. A requirements-first variant generates the design from the requirements. A design-first variant generates the requirements from the design (source L60-64).

The `requirements.md` file "uses EARS (Easy Approach to Requirements Syntax) notation to provide structured, testable requirements" (L66). Each requirement follows this pattern (L68-71):

```text
WHEN [condition/event]
THE SYSTEM SHALL [expected behavior]
```

The page lists testability as a benefit: "Each requirement can be directly translated into test cases" (L83). Before design, Kiro can analyze the requirements for inconsistencies, ambiguities, conflicting constraints, and gaps (L87).

## Limits of the Kiro Feature Specs evidence

- The page shows only the event-driven `WHEN` pattern, not the other EARS patterns.
- "Can be directly translated into test cases" is a vendor claim, not a measured result. The test derivation is on [kiro-correctness-property-based-tests](./kiro-correctness-property-based-tests.md).
- The page does not map EARS to Gherkin or to Given/When/Then scenarios.

Used by: [behavioral-acceptance-ears-loops](../research/behavioral-acceptance-ears-loops.md).

_Source: https://kiro.dev/docs/specs/feature-specs/ · Updated: 2026-12-20_
