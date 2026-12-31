# Early curds and composed specs

Use this in-dialogue path, not Quick, for a curd ready before its parent.

## Boundary

Settle the child's scope, checks, dependencies, exclusions and consequential decisions first. Open parent forks must not affect its contract. Saving either draft needs no approval. The [execution gate](../SKILL.md#execution-gate) requires the user to select both child and route before dispatch.

## Composition

Resolve the parent and child paths with `scripts/mold.pyz artifact-path specs <slug>`; read `path` from each JSON reply. Use a distinct child slug. The child uses `source: mold-curd-mini-spec`, `status: draft`, the mini-spec schema in `mini-spec-mode.md`, and a required `## Parent` section:

```markdown
## Parent
- Spec: <parent slug>
- Goals: G-1, G-2
- Depends on: <child slugs or none>
- Frozen decisions: F-1, F-2
```

List each child in the parent's `## Curds`: slug, resolved path, `G-n` clauses, dependencies, route and state (`draft | cooking | cooked | integrated | superseded`). Keep open parent work there, not child acceptance text. The child owns its contract, not parent completion. Mint only after `scripts/mold.pyz validate-spec --strict` and read-back.

Contract changes require a new revision and execution decision. Never overwrite a cooking or cooked child. Before integration recheck parent decisions and file overlap. Return conflicts to Mold; never silently rewrite either contract.

## Cook selection

Skip the offer if both choices are clear. Otherwise show the child contract, dependencies, footprint and remaining parent work. Ask one route question via [the question transport](../../cheese/references/ask-user-question.md) only for an unresolved destination when the user wants Cook:

- **Cook here in isolation.**
- **Cook in another worktree.**
- **Keep shaping** — no dispatch.

If the user names only the child, the selection covers the scope or plan, not the dispatch route. Record the selected route beside the child in `## Curds`. Execute only that route. A route change requires a new selection.

For **Cook here in isolation**, use one isolated coder or worktree. Follow [Handoff](../SKILL.md#handoff): validated standalone path or [ready bound result](curdle.md#finalization), never held or stale inputs. The orchestrator retains parent dialogue state.

For **Cook in another worktree**, hand off the validated child and its revision or digest without starting local Cook or publishing local execution refs. The user invokes Cook there with the [requested flags](../SKILL.md#handoff):

- Standalone only: `/cook --spec <path>`. Use the resolved path for a shared corpus. Otherwise send the complete portable spec and use its destination path, never a bare slug or local-only path.
- Bound: supply `/cook --result <result-path>` only for a [ready result](curdle.md#finalization) whose refs and coverage validate at the destination. Otherwise stop. Never fall back to `--spec` or local dispatch.

Resume parent dialogue. Log results and new constraints. The user chooses when to build more.
