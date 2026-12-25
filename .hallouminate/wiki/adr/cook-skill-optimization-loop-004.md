# ADR-004 — Search at Haiku, validate at Sonnet, graduate at Sonnet, Opus, and Fable

> **Historical record for #728.** The design was accepted at the time but
> did not ship. The owner chose to retire it and preserve the rationale.
> [Skillz owns the optimization workflow](../skill-optimization-landscape.md#owner-rulings-for-autoimprove-runs);
> this record does not set current policy.

**Status:** accepted · **Spec:** `cook-skill-optimization-loop` · **Forks:** F-4, F-5

## Context

Each candidate evaluation is a set of real agent runs; the MCP prefix alone
is about 5k tokens per cell, cache-written every fresh session
(`tilth-sonnet5-cost-attribution`). gskill's Haiku-to-Sonnet transfer claim
is self-reported. The user has appetite to measure the promoted skill on Opus
and Fable, the models that actually run /cook.

## Decision

GEPA searches at Haiku for volume. The validation split runs at Sonnet once
per accepted candidate (F-5, agent-decided, vetoable) so a Haiku-only win is
caught before graduation spend. Graduation evaluates seed and best on the
sealed holdout at Sonnet, Opus, and Fable, one rep each, and promotes only
when the candidate is non-dominated on every model.

## Alternatives

- Sonnet-only graduation: cheapest; measures the skill on one model.
- Search at Sonnet: highest fidelity; roughly three times the search cost.

## Consequences

- Graduation cost is one holdout pass per model, three models.
- The Fable model id and pricing row must exist in tilth `MODELS` and
  `pricing.yaml`; `graduate` fails loudly when they do not.
- The model is recorded per row, so a later analysis can test the transfer
  claim directly.
