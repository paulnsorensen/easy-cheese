# Escalation tiers and the spec-discovery check

This is `/cheese` preparation for a `cook` intent. A `mold` intent skips these tiers and goes to user mode.

## Before the tiers

1. Honor typed continuations. For a named spec, skip discovery and never write another.
   Pass a selected standalone spec by path. Full or planned work requires the ready result below.
2. For a selected build, send Cook the decisions, exclusions, amendment and approval.
   Cook has Mold complete and validate missing inputs silently, even on leverage. Never restart discovery or approval.
3. For fresh standalone work, use Cook's [clarity check](../../cook/SKILL.md#standalone-fast-path).
   Use tier 1 on a pass, tier 2 if evidence could settle eligibility.
   Otherwise keep the build with Cook for Mold preparation. With no clear plan, Mold recommends one and waits once.

## Escalation tiers

**Tier 1: eligible small change.** Run the specification discovery check. Stop here for a match handled below.
Otherwise, check the leverage triggers in `routing-policy.md`.
If new evidence reveals a trigger, pass its id to Mold in user mode for the open design; tier 1 never mints a mini-specification for it.
When zero triggers fire, invoke `/mold`'s agent mode to write a mini-specification.
`/mold` owns that write target and resolves it through `artifact-path specs <slug>`.
Never name a literal specification path for `/mold`.
`/mold` returns the spec and any choices that it decided and shows. Announce its path and those choices, then dispatch `/cook --auto --spec <spec-path>` in the same turn.
The user's request for this small change is the approval, so ask no Cook question. With `--safe`, show the gate first.
The [coherence check](../../mold/references/handshake.md) and Cook's spec-hold refusal still apply.

**Full or planned scope** requires Mold finalize, unlike standalone work. Stop on holds or a result that is not ready.
Dispatch the exact `command` that finalize prints.
It has the form `/cook --auto --result <result-path>`.
Do not rebuild it from the spec path or a bare slug.

**Tier 2: missing evidence.** Use `/culture` or `/briesearch` internally once for the specific gap.

Before a `/briesearch` call, allocate the parent mini-specification slug.
Derive that slug from the request, and pass it with the question.
`/mold` writes the returned provenance line and artifact link into that mini-specification at tier 1.
Set `invocation: sidechain` on every internal `/briesearch` call.
An internal call never asks the user a question.
It returns `needs_input` with the open question instead.
Tier 3 owns every user question on this path.

Recheck with that evidence. Use tier 1 only on a pass.
If preparation is needed, follow the pre-tier rules without repeating tier 2.

**Tier 3: unresolved choice.** Ask one targeted host-routed question only if the answer changes what to do.
Apply the answer to the original request. Do not ask whether to start a known route.

`--safe` does not skip escalation.
For `--safe`, it inserts a handoff gate before the final dispatch.
The default chain stays recommended. Offer `/cook <spec> --safe` as the alternative.

## Spec-discovery check

Before a tier-1 dispatch, look for an existing specification that covers the request.
Specifications use the durable XDG corpus from `default_root_for_phase("specs")`.

- **hallouminate present** — `ground` the candidate spec text against the `cheese-durable` corpus for a near-duplicate (semantic match across every project's durable specs). Detect-and-degrade per [`optional-plugins.md`](optional-plugins.md).
- **hallouminate absent** — use `resolve_slug(candidate_slug, phase_hint="specs")` from `src/easy_cheese/shared/paths.py`.
  Report once that matching uses names instead of semantics.
  This preserves slug deduplication without hallouminate.

Reuse only a current specification that matches the requested scope and decisions. Discovery cannot select a plan or clear a hold.

1. **One clear match** — surface its path. For Full or planned work, finalize only the selected scope; send unselected work for Mold preparation.
   For a matching standalone change, dispatch `/cook --auto --spec <resolved-spec-path>` subject to Cook's holds. Do not write a duplicate.
2. **Multiple plausible matches or one weak match** — under `--safe`, let the user select a candidate.
   Otherwise ignore the weak match. Return to tier 1's leverage check: only zero fired triggers mint a new mini-specification.
3. **No specification** — continue silently with that same check.
