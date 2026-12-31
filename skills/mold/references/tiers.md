# Tiers — scale the ceremony to the job

Mold picks a tier at the end of the Bounds pass (`../SKILL.md` Flow step 1), once the goals, non-goals, and shape-check verdict are on the ledger. `python3 skills/mold/scripts/mold.pyz tier` applies the rows below. Announce its `line` before the first fork question:

```text
tier: quick (no fired trigger, verdict low, no open fork)
```

The user overrides with the `quick`, `light`, or `full` knob at any time. Mold upgrades on its own when the evidence changes. It never downgrades silently.

## The three tiers

| Tier | Enter when every condition holds | Runs | Skips | Artifact → handoff |
| --- | --- | --- | --- | --- |
| **Quick** | Cook's [Standalone fast-path](../../cook/SKILL.md#standalone-fast-path) **clarity check** passes (even for a contextual plan), with zero fired leverage triggers; verdict `low` or skipped for greenfield or one private function; no open consequential fork | Bounds, wiki probe, strict mini-spec validation | Shape, Sketch, Grill, Validate and Prototype cycles, fork taste test, typed planner, full coherence checklist, ADRs, follow-up publication | draft mini-spec per [`mini-spec-mode.md`](mini-spec-mode.md); `validate-spec --strict`; after a user Cook request, standalone Cook by selected spec path |
| **Light** | Clear goal; `low` or `medium`; ≤2 consequential forks; no new cross-module public seam; one expected curd | Bounds with `G-n`, Ground, Shape for open forks, Sketch for a changed public seam, fork taste test, goal coverage and narrowing delta, agent coherence check, Curdle | Grill unless requested or high-blast; typed planner; issue publication | draft full spec (`source: mold-handshake`); after a user Cook request, standalone by spec path, never bound |
| **Full** | Anything else, including `high` or `[?]`, ≥3 forks, new cross-module public seam, public contract change, cold executor (spec alone, no conversation), ≥2 expected curds, Diagnose or `full` knob | The whole Flow, including early curd checks | Nothing | draft spec + validated `PlannerResult` + `CurdPlan`; finalize selected scope and pass ready direct refs |

A fired leverage trigger rules Quick out. Its [fork](../../cheese/references/routing-policy.md#leverage-triggers) is consequential. Use Light or Full. Both require the [coherence checklist](handshake.md); Light marks inapplicable boxes `n/a: <reason>`. Spec writing never grants Cook consent.

## Upgrade rules

Upgrade the moment any condition breaks. Announce the new tier with its trigger and keep every ledger entry.

- A consequential fork opens after Quick's bounds pass → Light. A choice at step 3 or step 4 of [the choice scale](../../cheese/references/leverage-scale.md) that opens in Quick counts as one: the `tier` command counts it in `--forks`. Keep the saved mini-spec as draft until the fork is picked.
- The shape-check verdict rises to `high` or `[?]` → Full, Grill mandatory.
- A second module or a new public seam enters scope → Full.
- The expected curd count reaches two → Full. The typed planner is required.
- The piece changes a public contract, or goes to a cold executor → Full (manifesto § 2). The `tier` command does not read these two facts. When it prints a lower tier, announce its `line`, then announce `tier: full (<public contract change | cold executor>)` before the first fork question.
- Cook returns `next: mold` on a Quick mini-spec → re-enter at Light with Cook's failure as prior evidence.

Downgrade only on the user's knob. Say what the lower tier skips before continuing.
A request to keep it short is not the `quick` knob. When a fired trigger keeps the tier above Quick, say so in one short line and name the trigger.

## What no tier skips

- The wiki probe and its ledger record (`grounding-recorded`).
- The agent-introduced-scope check: every distinguishing noun traces to the user's words.
- `validate-spec --strict` on whatever artifact ships.
- The user's say on every consequential fork.
- The leverage-trigger check: a fired trigger never lands in Quick.

## Relationship to `/cheese`

`/cheese` enters mini-spec mode directly at tier 1 when the clarity check passes. Mold's Quick tier writes the same validated draft without a separate approval turn. A `mold` intent from `/cheese` still enters user mode and tiers itself here. Apply the [execution gate](../SKILL.md#execution-gate) at every tier. The user's build decision does not replace the checks for that tier.
