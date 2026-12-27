# Agent-invoked mini-spec mode — full procedure

Read this when `/mold` uses agent-invoked mini-spec mode. This mode is the tier-1 escalation from `/cheese`, per `SKILL.md` § Agent-invoked mini-spec mode. It provides the full procedure, mini-spec schema, and `## Provenance` rules.

1. **Derive slug** from the user's ask (kebab-case noun-phrase, ≤ 4 words).
   Check the leverage triggers in `../../cheese/references/routing-policy.md` first. A mini-spec always carries `leverage: []`. When any trigger fires, refuse the mint, name the trigger ids, and return the ask to `/cheese` for `/mold`'s user mode.
   2. **Write the resolver-owned `<spec-path>`** with the mini-spec schema below. Resolve it: run `python3 skills/mold/scripts/mold.pyz artifact-path specs <slug>` and read `path` from its JSON reply. Never hardcode a repo-local spec path: the resolver anchors it at the durable corpus, matching the Curdle step.
2. **Validate the minted spec** with `python3 skills/mold/scripts/mold.pyz validate-spec --strict <spec-path>`. Stop on a nonzero exit; no malformed or legacy-compatible artifact advances to Cook.
3. **Return the resolved spec path and the choices.** Print the shown choices and the count of recorded choices, as the first paragraph of [`handoff-menus.md`](handoff-menus.md) defines them. A table with no rows needs no reprint. Two callers use this mode:
   - `/cheese` called Mold for a change that the user already asked for. Return the path and the choices, and ask nothing. `/cheese` starts Cook, because no trigger fired and the request is the approval.
   - The user started Mold, or Cook's prototype loop called it. A saved draft is not a Cook command. Show the spec and ask one direct Cook question through [`../../cheese/references/ask-user-question.md`](../../cheese/references/ask-user-question.md). When the user selects Cook, pass the spec path to standalone Cook. Otherwise keep shaping without dispatch.
   A clear mini-spec needs no pointer or planner.
4. **Append `--hard`** to a selected Cook command when the user passed the flag. Plate alone runs the gate.

The full coherence checklist does not fire in this mode. Saving the mini-spec needs no user approval. The agent-introduced-scope check still runs implicitly. Every distinguishing noun in the mini-spec must come from the user's input or the tier-2 `/culture` or `/briesearch` synthesis. Record that synthesis in `## Provenance`. Never add any other noun. The mini-spec records only the user's request and the choices table. It never presents the agent's interpretation as the user's request; a choice that the agent made is an `AD-n` row.

## Mini-spec schema

Mini-spec mode always writes `shape: single`, so `landing.layers` stays `[]`. Do not add an inline `#` comment inside the `landing` block. The front-matter reader keeps the comment as part of the value. An early in-dialogue curd uses the same body shape but `source: mold-curd-mini-spec`, a required `## Parent` section, and the procedure in [`early-curds.md`](early-curds.md).

```markdown
---
slug: <kebab-slug>
status: draft
source: agent-mini-spec
created: <YYYY-MM-DD>
confidence: <low | medium | high>
intent: <one-sentence restatement of the user's ask>
blast_radius: low | medium | high
leverage: []
inputs: <one-line>
outputs: <one-line>
agent_resolution: []
landing:
  shape: single | orthogonal_flat | stacked_linear | diamond_stack
  layers: []
  per_layer_green: required | tip-only
  review_fixes: fold | top-up
verification: <one-line: the obvious check>
---

## Contract
<one paragraph: behavior change, scope boundary>

## Decisions

One row per choice. `F-n` is a question the user answered; `AD-n` is a choice the agent decided. A step 4 choice is always asked, so it is an `F-n` row. A table with no rows is valid. Give every cell a value. For the step, the facts, and the closed sets, see [`leverage-scale.md`](../../cheese/references/leverage-scale.md).

| Id | Step | Requirement | Alternative | Location | Later cost | Precedent | Blast radius | Confidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| F-n | <1-4> | <EARS requirement> | <the alternative the user rejected> | <class \| module \| cross-module \| contract \| scope \| grand-plan \| delivery-plan> | <contained \| spreading \| structural \| n/a> | <path:line, quoted user words, or none> | <low \| medium \| high> | <certain \| speculating \| don't know> |
| AD-n | <1-3> | <EARS requirement the agent decided> | <the alternative the user can veto> | <class \| module \| cross-module \| contract \| scope \| grand-plan \| delivery-plan> | <contained \| spreading \| structural \| n/a> | <path:line, quoted user words, or none> | <low \| medium \| high> | <certain \| speculating \| don't know> |

## Grounding

Add exactly one row for each probe. Record the real outcome. Never invent a row.

| Probe | Outcome | Evidence |
| --- | --- | --- |
| wiki | <hit \| miss \| unavailable> | <wiki path and one-line finding, or what was attempted> |
| explorer | <hit \| miss \| unavailable> | <explorer digest path and one-line finding, or what was attempted> |

## Acceptance
- AC-1: <verifiable check 1>
- AC-2: <verifiable check 2>

## Acceptance demonstration
Optional on a Quick-tier mini-spec (`source: agent-mini-spec`); include it when a realistic end-to-end check is not obvious from `## Acceptance`, or when a verification condition does not hold. Required on an early curd (`source: mold-curd-mini-spec`). When present, `validate-spec --strict` checks it: behavior work fills all seven rows, each non-empty, and non-behavior work writes one line instead: `n/a: <reason>`. When this section is `n/a: <reason>`, the block goes at the end of `## Acceptance`.
Include one plausible false success and how the check rejects it. Keep rows independent of the implementation.

| Field | Value |
| --- | --- |
| User task | <what the user wants done> |
| Input | <concrete input> |
| Entrypoint | <command, API, or UI the user touches> |
| Expected result | <observable outcome> |
| Real boundaries | <real systems crossed, not mocked> |
| False success | <plausible wrong result and how the check rejects it> |
| Evidence | <artifact or output that proves it> |

Proof: <the claim, as a person observes it>
- check: <the command or action that shows it>
- holds: <condition> (<evidence>)
- make true: <condition> (<AC-n that makes it true>)
- cannot: <condition> (unproven: <what stays unproven>; reduced claim: <what the check shows>)

## Test Contracts
Optional. Include this section only when the spec benefits from it.

| Acceptance ID | Interface referent | Outermost stable seam | Expected failure | Mode | Interface version | Matrix rows |
| --- | --- | --- | --- | --- | --- | --- |
| AC-1 | <public interface> | <existing outer seam> | <expected failing assertion> | tracer | | |
| AC-2 | <public interface> | <existing outer seam> | <expected failing assertion> | contract-matrix | <ratified version> | <row 1><br><row 2> |

## Non-goals
- <what we are NOT changing>

## Provenance (tier 2 only)
- culture: <one-line synthesis of what /culture concluded>
- briesearch: <one-line synthesis>; artifact: <absolute report path returned by research-layout>
```

Mini-spec mode writes `shape: single` unless the user named a shape.

`## Provenance` appears only when `/cheese` reaches tier 2 before falling into tier 1. This occurs when `/culture` or `/briesearch` supplies context absent from the original input. Omit the section when tier 1 fires on the raw input.

### Briesearch sidechain contract

Mold owns the dialogue and the approval state for every research request. Apply these rules to each `/briesearch` call:

- Send `invocation: sidechain` in the request. A missing value defaults to `top-level`, which releases the run from Mold's control.
- Send `allow_question: false`. Mold asks every user question itself.
- Reuse the Mold parent slug for the request. Do not derive a second slug. The parent slug also names the research artifact.
- Record the full absolute report path returned by `research-layout` in the `artifact:` field. This link preserves the citations. It lets `/cook` or any later skill read them again without new research.
- Map a `don't know` result to an open hypothesis. Record no `outcome`. Keep Curdle blocked until new evidence or an explicit `[TBD]` decision settles it.
- Omit `artifact:` only when `/briesearch` reads local code patterns and writes no durable file.
