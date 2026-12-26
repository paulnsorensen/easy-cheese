# Subagent routing policy

> **Provenance:** This file mirrors `architecture/subagent-routing-policy.md` in `repo:dotfiles:wiki`.
> The wiki copy is authoritative.
> This mirror lets easy-cheese use the policy without a wiki request.
> When they differ, update this mirror to match the wiki.
> Use `/harness-doctor` to check drift.
> Source specification: `subagent-routing-overhaul.md` PR1 workstream item 7.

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
| mold gate | the design dialogue | full spec vs small behavior; tier check | spec-sized: warn to upgrade. Use the harness-detected tier-upgrade command from § Roles x tiers. Then dispatch the fresh-context decomposer on draft spec text. Curds land in the approved artifact. small: use the mini-spec fast path at the current tier |
| cook gate | the spec (curd block, else AC count and edit-site estimate) | single vs fan vs decompose-first; wave plan; transport | curds present: start each wave's ready curds together, at most four at a time. un-curded small: use one coder. un-curded big: dispatch the same decomposer. Then announce "12 ACs -> 5 curds, 2 waves, up to 25 agent dispatches." and start; ask only with `--safe`. |
| age router | Scoped semantic evidence, effort, workload, and host capabilities; Affinage also supplies comments and CI status | Subject assignments and per-worker effort | Normal/deep protect conventions, altitude, and reframe. Mandatory risks add specialists. Overall separates all subjects. The versioned planner records coverage and dispatch batches. |
| pasteurize gate | symptom shape + review-surface score over the suspect range | shallow vs deep; fan width | fan width 1/2 for a regression over a tight or wide range. Width 3 for a heisenbug, race, or perf-regression. Width 3-5 for a cold bug with no diff to anchor to. `src/easy_cheese/shared/fanout/pasteurize_route.py` computes the width. Clean stack trace plus deterministic repro: stay at the current tier. Heisenbug, race, cross-module, or perf regression: warn-upgrade before hypothesis formation |

## Roles x tiers (all three harnesses)

| Role | claude | codex | OMP | effort | notes | tier |
|---|---|---|---|---|---|---|
| explorer | sonnet | sol | task | low (from medium) | judgment-shaped digests stay sonnet (KG playbook Table IV doctrine); haiku fits only schema-constrained scans | default |
| researcher | sonnet | sol | (researcher agent) | medium | unchanged | default |
| coder | sonnet | sol | task | medium | gains ESCALATE contract; delegation IS the downgrade | default |
| verifier | haiku | luna | tiny | low | "verify exactly one claim"; schema-constrained; the cheap severity-filter leg | cheap |
| reviewer | opus | astra | slow | dial: low/medium fast pass, high thorough | pinned strong; count and effort follow the age router | powerful |
| reviewer (taste-test) | sonnet | sol | task | medium | checklist-shaped seven-lens verdict; severity-report stays opus | default |
| gate-runner | haiku | luna | tiny | low | gate command → failures + counts digest; compatible: whey-drainer | cheap |
| planner / integrator | orchestrator | orchestrator | plan/default | high at mold | the integrator is parent-owned; the planner is a delegated fresh-context worker | powerful |

Tier-upgrade commands (move to the `powerful` tier):

- claude: `/model opus`, then `/effort`.
- codex: `gpt-6-astra`. The codex models are `gpt-6-luna` (cheap), `gpt-6-sol` (default), and `gpt-6-astra` (powerful).
- OMP: the `strong` model role, or `slow` for high effort.
- other hosts: the generic model upgrade.

Claude note: Opus 5 recalls more findings, so the report-everything contract (§ Cross-cutting contracts, item 2) fits it well.

Scoper: deleted everywhere.

## Leverage triggers

Evaluate the table at classification time from the ask and the code it names, before any diff exists.
A fired trigger rules out Quick, requires strong review, and lowers Mold's specification threshold.
When enough is known to shape the work, pass every fired id to `/mold` in user mode so the user steers the consequential choices.
Record fired ids in the spec's `leverage:` frontmatter list.

Mold chooses Light or Full after Bounds using its [tier and upgrade rules](../../mold/references/tiers.md).
A bounded change can stay Light. A public contract change or a cold executor requires Full even if the tier command reports a lower tier.
Routing to Mold does not authorize Cook.
With zero fired triggers, the Cook fast-path and tier-1 mini-spec remain available under the usual clarity checks.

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

1. **Grounded verdicts** — each reviewer receives the evidence slice for its check.
   Each verdict cites diff hunks, specification lines, or test output.
   Return `escalate` when evidence cannot settle a claim.
2. **Report-everything reviewers** — severity-conservative phrasing is banned in reviewer prompts; filtering happens in the reconcile/verifier pass.
3. **Fan-in envelope** — fixed schema, `status`/`next`/`artifact`/orientation plus SCOPE (owned/untouched), EVIDENCE, ASSUMPTIONS, RISKS. Workflows validate the envelope mechanically (validation is not routing; thin-wrapper rule holds). See `handoff-gate.md` § Fan-in envelope fields for the documented schema.
4. **Delegation restraint** — delegate only independent and substantial tracks.
   Do not delegate verification of your own work.
   Use one agent when one is sufficient.
   Do not delegate work that needs only a few tool calls.
