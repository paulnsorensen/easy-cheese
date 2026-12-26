# Leverage is the ceremony axis — mold asks only about high-leverage forks

Decision from the 2026-09 mold ceremony assessment (PRs #632–#636). Facts below are the ones a future agent would otherwise rederive.

## The problem measured

Session analytics queried 2026-09-07 from `~/.cache/dotfiles/session-analytics/sessions.duckdb` (last 60 days, Claude harness, whole-session span, n=16 mold vs n=7 cook/cheese-without-mold): mold ran a median 320 tool calls, 6.5 AskUserQuestions, 6.5 sub-agent spawns, and 443 minutes wall clock; only 5 of 16 runs reached a spec write. The adherence page (`analytics/skill-adherence-2026-08-30.md:16`) reports n=20, ~10 questions per run, and 249 minutes because it uses a longer window and an active-minutes span with idle capped at 10 minutes. The two windows agree on the shape, not the digits. That page also measured **zero `tilth_deps` calls across every mold and cook run**, so the shape-check blast-radius verdict that gates Grill never fired.

Root cause: ceremony was keyed to ambiguity and scope size ("one or two files", "has a failing test", "missing acceptance criteria") and question volume was keyed to noun count (per-term scope approval, per-bullet non-goals, per-noun binding, four approvals per follow-up). Nothing keyed to stakes. "Sliced Bread", "spine", and "deep module" had zero hits across 127 skill files.

## The decision

**Leverage picks whether the user steers; ambiguity picks the artifact.**

- `cheese/references/routing-policy.md` § Leverage triggers is a closed table of ids: `auth`, `irreversible`, `concurrency`, `contract`, `destructive`, `new-slice`, `cross-slice-dep`, `invariant-gap`. Any fired trigger routes to `/mold`'s user mode; zero triggers keep the ask on the cook fast-path or a tier-1 mini-spec (`leverage: []` in frontmatter, refuses to mint when a trigger fires). Fired ids travel in the handoff packet's `leverage:` key, land in the spec's `leverage:` frontmatter (mini-spec and full template), and `/age` preserves the list as context evidence. The table's `/age` column names finding dimensions, not dispatch targets.
- **Consequential fork** was defined once, in `age/references/voice.md`: a fork that fires a leverage trigger, changes a crust or import direction, or changes user-visible behavior or output. Everything below that line was `[AGENT-DECIDED]` by default with a vetoable alternative in the ledger. Grill skips below-the-line items; `[AGENT-DECIDED]` calls never earn an ADR. **Superseded for Mold and Culture (2026-12-21):** the four-step choice scale in `cheese/references/leverage-scale.md` decides which choices are questions, and `mold.pyz choice-step` computes the step. A consequential fork is now a choice that is a question at the setting in force (step 4, or step 3 while the setting is `ask`). Age, Cook, and Cheese keep the old criteria; the trigger list and routing did not change.
- **Sketch is placement, not signatures.** `## Interface sketches` keeps its schema name and carries a Placement block (slice, spine step, public interface, private, crust delta, arrows). The concrete-seam rule (write bodies under ~20 lines) is gone; bodies belong to `/cook`.
- **Four handshake audits, one table.** Agent-introduced scope, non-goals, entity binding, and follow-up disposition populate one scope audit table with defaults; one confirm approves the defaults. Only leverage rows and unresolved ALIAS / NEW ENTITY bindings keep their own approval turn; they render `needs your verb` and the confirm never covers them. A confirmed `drop` default writes the same rejection record as a typed drop.
- **Shape check is a precondition.** Cook's Contract requires the printed block, or the `shape check skipped: single-module change` line, before any edit. Mold's Sketch requires it when the change touches more than one module or adds a public interface. Cook stops before a new crust export, a cross-slice import of an internal, or a contract change the spec does not name.
- **Composition with the tiers and the altitude tag.** Main landed #619 (Quick / Light / Full tiers, `mold/references/tiers.md`) and #616 (goal pin and altitude tag, [`mold-goal-drift-gate`](./mold-goal-drift-gate.md)) while this stack was open. They compose rather than compete: the tiers pick how much of the Flow runs from the shape-check verdict, fork count, and curd count, and a fired leverage trigger rules Quick out. A user fork must pass both tests, the altitude tag (it names the acceptance criterion, seam, or non-goal it moves) and the leverage line; failing either makes it `[AGENT-DECIDED]` or a follow-up candidate.
- `cheese/references/sliced-bread.md` is the pipeline's shared architecture vocabulary, linked from mold Sketch, shape-check, cook Rules, and age `encapsulation`.

## Constraints that shaped the edits — do not re-litigate

- Skill bodies are capped at 3,600 estimated tokens (`TARGET_TOKENS` in `.github/scripts/validate_skills.py`; `.github/skill-budgets.json` only records per-skill grandfathered sizes). Mold's SKILL.md sits at the cap; every addition there must point at a reference instead of restating. Three of the five PRs tripped this, and the review fixes tripped it again.
- Supported context risks map to review subjects through `age_route.RISK_MAPPINGS`. Unmapped leverage triggers remain evidence; they do not become implicit dispatch overrides.
- The handshake checklist labels and `gate_graph.py` `COHERENCE_GATES` are compared by a prose-sync test; edit both, then regenerate `mold.dot` with `scripts/mold.pyz gate-graph --render dot --out skills/mold/scripts/mold.dot` and run `just wedge-build`. Commit the regenerated skill archives.
- The taste-test schema field `consequential` was kept; prose redefines what qualifies. Renaming it would touch published schemas for no behavior change.
- `## Interface sketches` was kept as the section name because it is a published `MoldSpecDocument` section with legacy fixtures. The content contract changed, not the name.
- Follow-up disposition phrases are pinned in order by `test_mold_followup_routing.py`; the batching was done around them, not by rewriting them.
- Gate ids `non-goals-audit` and identity nouns were not merged; `test_gate_graph.py` pins them and they still describe real gates.

## Why rules, not steps

The adherence page's core finding: imperative rules and preconditions on the next artifact are followed every run; numbered steps with a degrade clause see ~1% adherence. Every change above is phrased as a precondition ("no block, no code") or a closed definition, never as a step.

## Outside support for the axis

Anthropic's [Rethinking Claude Code best practices](../sources/rethinking-claude-code-best-practices.md) (2026-12-16) sorts human attention in a similar way: a hard rule is for a mistake that a person cannot take back, and the agent owns the rest. Its axis is reversibility, which is narrower than the leverage table: a `contract` or `new-slice` trigger can be reversible and still belong to the user. The post does not change this decision. [Human, agent, and control roles](../architecture/human-agent-control-roles.md) gives the full split and the open conflicts.

## Open

Whether `[AGENT-DECIDED]` by default actually drops questions per run to the 1–2 range is unverified until the next analytics pass. The count before the choice scale is a median of 3 questions per Mold run (7 runs, 2026-10-18 to 2026-12-20), with its query text in [mold-questions-per-run](../analytics/mold-questions-per-run.md); the count after it is [issue 978](https://github.com/paulnsorensen/easy-cheese/issues/978). The 28 Bash calls per run vs 1 explorer is a delegation problem these PRs only partly address.

_Source: deployment reference correction for [PR #729](https://github.com/paulnsorensen/easy-cheese/pull/729); outside support section from ingest hash fdccaebec6490340 · Updated: 2026-12-22 · Supersedes: extensionless launcher references from the initial Wedge proposal._
