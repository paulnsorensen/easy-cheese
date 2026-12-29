# Agent resolution

Resolve agent capabilities before dispatch.
Agent names are hints.
The runnable contract defines the work, tools, permissions, isolation, minimum power, effort, and topology.

## Resolution order

Apply these gates in order for every requested agent:

1. **Capability floor.** Reject candidates that lack a required tool, write capability, permission boundary, or isolation property.
   Missing required tools or write capability stops dispatch.
   Do not pretend that prompting supplies them.
2. **Minimum power.** Power is `cheap | default | powerful`; effort is `low | medium | high`. Reject a candidate known to be below the requested power. A candidate whose power is unknown is eligible only as the final fallback and sets `degraded: true`.
3. **Specificity.** Among eligible candidates choose an exact easy-cheese specialist, then a compatible specialist, then a general worker.

When the host cannot restrict tools, an eligible specialist or general worker can fill a read-only role only when the caller states an explicit no-write constraint.
This includes an artifact-capable Explorer under the same explicit no-write constraint.
Record `permission_enforcement: prompt-only` and set `degraded: true`.
Prompt-only enforcement cannot satisfy write work or stronger isolation.

## Required artifact block

Every canonical artifact written by a run that resolves or dispatches agents carries the same `agent_resolution` block. Preserve rejected attempts: resolution provenance is part of reproducibility, not debug trivia.

```yaml
agent_resolution:
  request:
    work: <bounded task>
    preferred_types: [<exact easy-cheese type>, <compatible type>]
    required_tools: [<tool-or-capability>]
    permissions: read-only | write
    isolation: none | fresh-context | isolated-worktree
    minimum_power: cheap | default | powerful
    effort: low | medium | high
  attempts:
    - type: <candidate type>
      model: <model id | unknown>
      power: cheap | default | powerful | unknown
      result: accepted | rejected
      reason: <why>
  resolved:
    type: <selected type>
    model: <model id | unknown>
    power: cheap | default | powerful | unknown
    effort: low | medium | high
    topology: inline | sequential | parallel | fan-out-fan-in
  fallback_reason: <null or why a lower-specificity candidate won>
  degraded: false
  permission_enforcement: tool-restricted | prompt-only
```

`request.required_tools` and `request.preferred_types` are nonempty.
`attempts` contains exactly one accepted entry.
Its type, model, and power match `resolved`.
Power ranks `cheap < default < powerful`.
Reject known underpowered candidates.
Accept unknown power only as the final attempt and set `degraded: true`.
Set `fallback_reason` to null when the resolution accepts the first preferred type.
Give every lower-specificity selection a nonempty reason.
`permission_enforcement: prompt-only` requires a read-only request and `degraded: true`.
All artifacts for one dispatch share the same resolution facts.
Do not change those facts between a phase report and its handoff.

## Halt conditions

- Halt when no candidate has every required tool.
- Halt when write work has no write-capable candidate.
- Halt when required worktree or fresh-context isolation is unavailable.
- Do not turn a known underpowered candidate into a fallback.
- Use unknown power only after you reject every known-power candidate.
- Record that degradation.

## Roles x tiers (spawn-primitive power and effort per role)

Resolve these defaults against the current harness inventory. The host owns the mapping from roles to model IDs.

| Role | Minimum power | Effort | Notes |
|---|---|---|---|
| explorer | default | low | judgment-shaped digests stay at a capable-but-cheap tier; schema-constrained scans may go cheaper |
| researcher | default | medium | unchanged |
| coder | default | medium | gains the ESCALATE contract; delegation IS the downgrade |
| verifier | cheap | low | "verify exactly one claim"; schema-constrained; the cheap severity-filter leg |
| reviewer | powerful | low \| medium \| high (dial) | judgment and risk review; count and effort follow the age router |
| explorer (binding only) | cheap | low | only a scoped caller check with explicit cheap power in the Age plan; no grading |
| reviewer (taste-test) | default | medium | seven-lens handoff checklist, one artifact, ≤2 correction rounds; measured fix-rate parity with severity-report at powerful (16% vs 12%, 2026-09 analytics) |
| gate-runner | cheap | low | runs the recorded gate command in the curd worktree and returns failures plus counts (≤2 KB); never edits; compatible type: whey-drainer |
| planner / integrator | powerful | high (at mold) | the integrator is parent-owned and never delegated; the planner is a delegated fresh-context worker |

The `planner / integrator` row names two separate jobs at one power and effort setting.
The **integrator** owns the approval loop and stays with the parent agent.
Never delegate the integrator.
The **planner** is a delegated worker.
Mold dispatches a fresh-context planner on a `PlannerRequest` and validates the returned writer view.
See [`../../mold/references/curdle.md`](../../mold/references/curdle.md) section Typed planner dispatch.
Resolve the planner through the resolution order above.
Record its `agent_resolution` block like any other delegated role.

A local skill table's `Effort` column defaults to this table for the matching role; override only with a stated reason (e.g. a router-driven dial).

## Phases x roles (per-phase model selection)

Select model and effort **per phase** from the phase role.
Do not inherit them from the dispatching orchestrator.
Always substitute `{model}` and `{effort}`.
An unsubstituted `{model}` makes the spawn use the parent model.

| Phase | Role | Minimum power | Effort |
|---|---|---|---|
| mold | planner / integrator | powerful | high |
| cook | coder | default | medium |
| press | coder | default | medium |
| age (first and final) | reviewer | powerful | per-assignment `effort`: low \| medium \| high, set by the age router |
| age (bounded caller check) | explorer (binding only) | cheap | low |
| cure | coder | default | medium |
| wiring task | coder | default | low — single-file glue, capped at ~20 tool calls |
| cook / cure taste-test | reviewer (taste-test) | default | medium |
| mold fork-coherence taste test | reviewer (taste-test) | default | medium |
| quality gates for a digest | gate-runner | cheap | low |

Resolve each phase against this table.
Apply the resolution order.
Record the resolved `model`, `power`, and `effort` in that phase's `agent_resolution` block.
Different models in consecutive phases are normal.
An unknown `resolved.model` is a degraded dispatch and requires `degraded: true`.

Check the observed model and effort in the host's execution record, not just the requested settings.
Keep the request intact. Record the actual selection in the accepted attempt and `resolved`.
If the host cannot confirm effort, keep the configured effort in the typed block and note `observed effort: unknown` in the report.
Mark missing evidence as degraded. Exclude unknown or mismatched settings from controlled comparisons.

## Local skill tables

Each dispatching skill declares a local `## Agent resolution` table with the columns `Work`, `Preferred types`, `Permissions/isolation`, `Minimum power`, `Effort`, and `Fallback`. The table narrows this shared algorithm; it does not replace it.
