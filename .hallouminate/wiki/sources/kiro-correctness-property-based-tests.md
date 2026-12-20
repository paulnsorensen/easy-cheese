# Kiro Correctness with Property-based tests

Kiro's official documentation page "Correctness with Property-based tests" (page updated 2026-08-04), last verified 2026-12-20, supports the claim that Kiro extracts properties from EARS requirements and generates property-based tests from them, as evidence of correctness rather than proof.
Canonical source: [Correctness with Property-based tests](https://kiro.dev/docs/specs/correctness/)

## From EARS requirements to Kiro properties

The Kiro correctness page says that a property "maps really well to our EARS requirements" (source L24). It gives an EARS-shaped property: "For any user and any car, WHEN the user adds the car to favorites, THE System SHALL display it in their list" (L31).

Kiro "extracts properties from your EARS-formatted requirements ..., determines which can be logically tested, then generates hundreds or thousands of random test cases when you choose to run them" (L55). Extraction happens in the design phase (L57). Property tests are optional by default (L65). When a property test fails, Kiro shows the failing scenario. The fix can change the implementation, the test, or the requirement (L69-73).

## Where Kiro property tests run

The page's capability table marks property-based testing as available in the Kiro IDE only. The CLI, web, and mobile surfaces do not have it (L8-10).

## Limits stated by the Kiro correctness page

The Kiro correctness page states its own limits (L47-51):

- Property tests give "evidence of correctness, not a proof".
- A property that is too weak or that states the wrong invariant "will pass while the real behavior is still wrong".
- Requirements that depend on external services or on non-deterministic behavior can need mocking or example-based tests.

The page maps EARS to properties, not to Gherkin. It reports no measured defect or productivity results.

Used by: [behavioral-acceptance-ears-loops](../research/behavioral-acceptance-ears-loops.md).

_Source: https://kiro.dev/docs/specs/correctness/ · Updated: 2026-12-20_
