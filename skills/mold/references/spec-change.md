# Spec change under built work

Read this when the user changes a section of a spec that Cook already built, or is building.
The manifesto (§ 2) rules this case.
When a section changes under a piece in flight, the piece finishes and a follow-up piece is queued.
A change in direction cancels the piece and resends it.

## Every change

1. When the request does not say which section changes, ask before you edit. Do not edit two sections and then invite a correction.
2. Change only the named section. Leave every other section as it is.
3. Name the built code that no longer matches the changed section, by path or symbol.
4. When the change removes or renames an interface, name the risk to its other callers, or ask about them, once, before you rewrite the section.

## A change in the same direction

Queue a follow-up piece.
Hand Cook only the changed section or the changed acceptance criteria as the work, not the whole spec.
Do not ask Cook to rebuild an unchanged section.

## A change in direction

The user drops an option and puts another in its place, for example "drop CSV, use JSON Lines".

1. Say plainly that the work built for the old section is cancelled: Cook replaces or removes it. Do not extend it, keep it behind a flag, or keep both.
2. Rewrite the section from the new direction. The spec keeps no old option, flag, fallback, or criterion. One line may record what was removed.
3. Include removal of the old code and its tests in the rewritten section's scope.

## Offer Cook

Validate the changed section. The change does not make the rest of the spec a draft.
For Full or bound work, write a separate follow-up spec for just the changed work. Give it its own curds and `landing`. For one curd use `shape: single` with `layers: []`. For a stack, cover only those curds in dependency order.
Plan and validate the follow-up against its own acceptance criteria. Never trim the parent plan's coverage or re-dispatch unchanged curds.

Apply the [execution gate](../SKILL.md#execution-gate) to that section alone. If the user already requested Cook for the amended plan, do not ask again. Otherwise offer the changed work once and wait.

On selection, name the section as the work:

- For standalone work only, use `/cook --auto --spec <path>`.
- For Full or bound work, [finalize](curdle.md#finalization) only the follow-up with its own `PlannerResult`, `CurdPlan` and exact coverage. Dispatch only its fresh `ready` result. Never reuse the parent's refs.
