# Agent-invoked mini-spec mode — full procedure

1. **Check leverage** per `../../cheese/references/routing-policy.md`. Quick requires `leverage: []`. When any trigger fires, refuse the mint and name the ids. Return a `/cheese` escalation for user mode; otherwise [upgrade](tiers.md) with decisions intact.
   For prototype Stabilize, resolve open design and input choices before writing.
2. **Write** the schema below at the durable `path` from `python3 skills/mold/scripts/mold.pyz artifact-path specs <slug>`. Derive a kebab-case noun phrase of ≤4 words from the ask.
   For a Cook plan, include the execution steps in `## Contract` and apply any clear amendment to both scope and steps. For prototype Stabilize, record the prototype log path in `## Provenance` even without tier 2.
3. **Validate** the saved file with `python3 skills/mold/scripts/mold.pyz validate-spec --strict <spec-path>` as a separate command. Require `valid: true` for the saved `spec_path`. For a Cook plan, read it back and check the steps against the final request, decisions and exclusions. Stop on a failed or missing check. No full checklist, pointer or planner.
4. **Hand back once:**
   - If the user approved only a handoff to Mold, show the plan and wait. Neither the original `/cook` nor later design answers select the plan.
   - For prototype Stabilize, the menu choice and answers about design or inputs are not Cook consent. Unless the user explicitly selected Cook for this plan, show the validated mini-spec and plan with the prototype log path and branch, and [ask once](../../cheese/references/ask-user-question.md): "Start Cook on this plan?" Wait. On yes, resume the calling Cook. On no, keep the draft and branch and return to the prototype menu without edits.
   - For `/cheese`, return path and choices without asking or dispatching. Print the shown choices and the count of recorded choices only for an unselected plan with rows. `/cheese` starts Cook, because no trigger fired and the request is the approval.
   - For a selected plan, privately return the checked steps and validator JSON to the calling Cook or start standalone Cook with them, never both.
   - Otherwise, including a Cook request without a clear plan, show the mini-spec, choices and recommended execution plan together. [Ask once](../../cheese/references/ask-user-question.md) and wait. Only on selection, resume or start Cook as above.
5. Use `--auto` by default. Substitute `--safe` when requested. **Append `--hard`** to the selected Cook command if requested. Plate alone runs the gate.

Keep only the user's request and choices. Record agent decisions as `AD-n`, never as user input. Trace every distinguishing noun to the user or tier-2 `/culture` or `/briesearch` synthesis. Record that synthesis in `## Provenance`.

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
