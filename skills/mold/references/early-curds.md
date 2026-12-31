# Early curds and composed specs

Read this when a concrete curd appears before the parent design is complete. This is an in-dialogue Mold path, not the leverage-free Quick path.

## Boundary

Mold may save a draft parent spec and a draft mini-spec without a separate extraction approval. Saving does not authorize Cook. No coder, worktree writer, `/cook` command, or automatic chain starts until the user explicitly selects that curd and a Cook route. Silence, a general approval of the idea, `--auto`, and a saved spec do not start Cook.

A curd is ready to mint only when its scope, acceptance checks, dependencies, and non-goals are concrete. Every consequential decision used by that curd must be settled. Open parent forks may remain only when they cannot change the curd's contract. If a parent fork can change it, keep shaping instead of minting.

## Composition

Resolve the parent and child paths with `scripts/mold.pyz artifact-path specs <slug>`; read `path` from each JSON reply. Use a distinct child slug. The child uses `source: mold-curd-mini-spec`, `status: draft`, the mini-spec schema in `mini-spec-mode.md`, and a required `## Parent` section:

```markdown
## Parent
- Spec: <parent slug>
- Goals: G-1, G-2
- Depends on: <child slugs or none>
- Frozen decisions: F-1, F-2
```

The parent `## Curds` section lists each child slug, its resolved spec path, covered `G-n` clauses, dependencies, selected route, and state: `draft | cooking | cooked | integrated | superseded`. Keep unresolved parent goals and forks in the parent. Do not claim that a cooked child completes the parent. Do not copy a child's acceptance text into the parent; the child is the contract for that slice. Validate each child with `scripts/mold.pyz validate-spec --strict`, then read it back. A failed check leaves the child unminted.

A changed child contract gets a new revision and a new execution decision. Do not overwrite an already cooking or cooked child. Recheck parent decisions and file overlap before integrating a Cook result. A conflicting result returns to Mold for reconciliation; it does not silently rewrite either contract.

## Cook selection

If the user already chose this child and its route, do not repeat the offer. Otherwise show the child contract, dependencies, intended footprint and remaining parent work. Ask one route question through [`ask-user-question.md`](../../cheese/references/ask-user-question.md) only when the user wants Cook and the destination is unresolved:

- **Cook here in isolation:** dispatch the selected child spec to one isolated coder or worktree. Bound curd execution also passes ready direct finalization refs. Keep Mold's parent dialogue state with the orchestrator.
- **Cook in another worktree:** give the user a command naming the child spec and its revision or digest. For local worktrees with a shared corpus, run `python3 skills/mold/scripts/mold.pyz artifact-path specs <child-slug>` and show `/cook --spec <path>`, where `<path>` is the `path` field of its JSON reply. For a destination without that corpus, supply the complete validated spec as a portable file and show `/cook --spec <copied-spec-path>`. The destination takes the user's Cook request as its own invocation. Never give a bare slug or a local-only path as if it worked in a cloud worktree.
- **Keep shaping:** dispatch none. The child remains a validated draft.

Start Cook only when the child and route are unambiguous. If the user names only the child, the selection covers the scope or plan, not the dispatch route. Record the selected route beside the child in the parent `## Curds` section. Execute only that route. A route change needs a new user selection, even when the scope and plan stay unchanged.

For **Cook here in isolation**, follow [`curdle.md`](curdle.md) § Finalization for bound curd work. Dispatch only ready `spec_ref`, `planner_result_ref`, `plan_ref`, and exact coverage. If finalization returns `saved-not-ready`, show its holds and do not dispatch bound execution. A clear standalone child can use `/cook --spec <path>` without machine finalization. Revalidate changed inputs. Do not ask again for routine ordering or grouping.

For **Cook in another worktree**, provide the validated spec and command without starting local Cook or publishing local execution refs. The destination treats the user's Cook request as its own invocation. `--auto` may chain phases after Cook begins; it never starts Cook by itself.

Continue shaping the parent after the isolated dispatch or command handoff. Record the child's result and any new constraints in the parent ledger. The user chooses when to Cook another child or the remaining parent scope.
