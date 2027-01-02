# Subagent routing policy

> The dotfiles policy (`architecture/subagent-routing-policy.md`) owns host configuration.
> Check it for drift with `/harness-doctor`. Resolve roles here through [agent resolution](agent-resolution.md).

## Goal

Each pipeline entry point sizes its own work when its evidence is available.
The phase selects the model tier.
Size and risk select reviewer and coder counts.
Each phase produces its own size evidence.
No universal scoper stage exists.
Use strong models only at serial bottlenecks.
Workers use frozen contracts at worker tier.

## The four sizing functions

| Entry | Free evidence | Decision | Output |
|---|---|---|---|
| mold gate | the design dialogue | full spec vs small behavior; tier check | spec-sized: warn to upgrade to the powerful tier through the host. Dispatch the fresh-context decomposer when the tier requires planning. Small: use the mini-spec fast path at the current tier |
| cook gate | the spec (curd block, else AC count and edit-site estimate) | single vs fan vs decompose-first; wave plan; transport | curds present: start each wave's ready curds together, at most four at a time. un-curded small: use one coder. un-curded big: dispatch the same decomposer. Then announce "12 ACs -> 5 curds, 2 waves, up to 25 agent dispatches." and start; ask only with `--safe`. |
| age router | Concrete questions and evidence, prior checks, effort and cumulative limits | Inline coverage and batches of independent readers | Keep a whole-diff generalist unless normal review proves the diff inert. Add specialists only for distinct material questions. |
| pasteurize gate | symptom shape + review-surface score over the suspect range | shallow vs deep; fan width | fan width 1/2 for a regression over a tight or wide range. Width 3 for a heisenbug, race, or perf-regression. Width 3-5 for a cold bug with no diff to anchor to. `src/easy_cheese/shared/fanout/pasteurize_route.py` computes the width. Clean stack trace plus deterministic repro: stay at the current tier. Heisenbug, race, cross-module, or perf regression: warn-upgrade before hypothesis formation |

## Roles x tiers (host examples)

Use the role and effort tables in [agent resolution](agent-resolution.md), not these example aliases.
Ask the harness for its current bindings and upgrade controls. Never infer a version from an alias.

| Role | claude | codex | OMP | effort | notes | tier |
|---|---|---|---|---|---|---|
| reviewer | opus | astra | slow | per assignment | Age selects effort | powerful |
| planner / integrator | orchestrator | orchestrator | plan/default | high at mold | the integrator is parent-owned; the planner is a delegated fresh-context worker | powerful |

## Leverage triggers

Evaluate the table at classification time from the ask and the code it names, before any diff exists.
For a build request that needs shaping, pass every fired id to `/mold` in user mode. The user decides consequential forks.
A trigger rules out Quick in Mold, lowers the threshold for writing a spec, and calls for strong review of the named risk. It does not launch an Age specialist by itself.
After Bounds, [Mold's tier rules](../../mold/references/tiers.md) select Light or Full.
With no trigger, apply the entry point's fast-path or mini-spec rules.
Record fired ids in the spec's `leverage:` frontmatter list.

| id | Fires when | `/age` finding focus |
| --- | --- | --- |
| `auth` | auth, secrets, crypto, or tenant isolation changes | security |
| `irreversible` | payments, ledgers, or any effect that cannot be rolled back | correctness |
| `concurrency` | idempotency, ordering, retries, or shared-state races | correctness |
| `contract` | schema, migration, protocol, public API, or a new export from a slice's public seam | encapsulation |
| `destructive` | production-destructive operations | correctness |
| `new-slice` | a new top-level domain slice or spine step | encapsulation |
| `cross-slice-dep` | a new import between slices, or a slice reaching into another's internals | encapsulation |
| `invariant-gap` | the change touches a named global invariant (uniqueness, balance, ordering, tenancy) that no integration test exercises | assertions |

The list is closed. The agent makes and records routine internal choices that fire no trigger as `[AGENT-DECIDED]`.
The table names finding dimensions, not worker assignments.
Preserve every fired trigger in the review context.
Map supported triggers to evidence-bearing risks through `age_route.RISK_MAPPINGS`, which selects investigation subjects.
Keep triggers without a direct mapping as evidence, as `../../age/references/fan-out.md` requires.
The coordinator interprets scoped evidence; the planner does not inspect diffs or infer risks from tokens.

## Cross-cutting contracts

1. **Grounded verdicts** — give each reader primary evidence and applicable trusted rules, not peer conclusions.
   Cite diff hunks, specification lines or test output. Return an open question when evidence cannot settle a claim.
2. **Parent reconciliation** — the parent deduplicates by cause and grades with the shared rubric. Age reserves independent adjudication for consequential disputes, within its budget and single expansion round. Unresolved disputes stay visible and ineligible for fixes.
3. **Fan-in envelope** — fixed schema, `status`/`next`/`artifact`/orientation plus SCOPE (owned/untouched), EVIDENCE, ASSUMPTIONS, RISKS. Workflows validate the envelope mechanically (validation is not routing; thin-wrapper rule holds). See `handoff-gate.md` § Fan-in envelope fields for the documented schema.
4. **Delegation restraint** — delegate only independent and substantial tracks.
   Do not delegate verification of your own work.
   Use one agent when one is sufficient.
   Do not delegate work that needs only a few tool calls.
