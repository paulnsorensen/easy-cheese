# ADR-003 — Promotion requires non-dominated on accuracy and tokens

> **Historical record for #728.** The design was accepted at the time but
> did not ship. The owner chose to retire it and preserve the rationale.
> [Skillz owns the optimization workflow](../skill-optimization-landscape.md#owner-rulings-for-autoimprove-runs);
> this record does not set current policy.

**Status:** accepted · **Spec:** `cook-skill-optimization-loop` · **Fork:** F-3

## Context

The user's direction is maximal results and lower token size. tilth's
graduation gate scores a scalar `cost_per_correct`, which lets a token cut
hide an accuracy drop. The rebuild measurements show cache-read tokens are
95% of all tokens, so tokens are a first-class objective, not a tiebreak.

## Decision

Fitness is a per-task vector `(correct, -tokens)` with
`tokens = input + output + cache_creation + cache_read` from the JSONL row.
GEPA keeps the Pareto front. Graduation reports `promote` only when the
candidate is non-dominated against the seed by paired comparison: accuracy
not worse within the paired CI and tokens not higher, strictly better on at
least one axis.

## Alternatives

- Outcome first, tokens as tiebreak: allows a small accuracy dip for a big
  token cut; rejected because the dip is invisible in the promoted skill.
- Scalar cost-per-correct: simplest; collapses the two objectives into
  dollars.

## Consequences

- Promotion is rarer; a candidate that trades accuracy for tokens holds.
- The seed is measured under the same skill arm as candidates, so the fixed
  MCP prefix cost cancels in the paired delta.
- tilth's graduation manifest schema gains no new metric; the two-axis
  decision lives in `agent_lab graduate`.
