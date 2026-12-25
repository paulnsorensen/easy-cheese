# ADR-002 — A candidate is the whole cook skill, code and command manifest included, and nothing shared

> **Historical record for #728.** The design was accepted at the time but
> did not ship. The owner chose to retire it and preserve the rationale.
> [Skillz owns the optimization workflow](../skill-optimization-landscape.md#owner-rulings-for-autoimprove-runs);
> this record does not set current policy.

**Status:** accepted · **Spec:** `cook-skill-optimization-loop` · **Fork:** F-2

## Context

The rebuild exercise's directive is to move nondeterminism into code to cut
tokens. A prose-only optimizer cannot follow that directive. The user asked
that the loop may create, edit, or change the packaged CLI and its bundled
API. `src/easy_cheese/skills/cook/commands.py:212` (`COMMANDS`) is that API;
`scripts/build_pyz.py cook` builds one archive from it.

## Decision

A candidate is a dict of components keyed by path: `skills/cook/SKILL.md`,
each `skills/cook/references/*.md`, and each
`src/easy_cheese/skills/cook/**/*.py` including `commands.py`. When any code
component changes, the candidate build runs `build_pyz.py --write-generated`
then `build_pyz.py cook --out-dir <overlay>` and cook's tests in a temporary
detached worktree; a failed build or test scores 0 with zero inference.
`src/easy_cheese/shared/`, `easy_cheese_schemas`, and
`skills/cook/phase-contract.yaml` are frozen inputs.

## Alternatives

- Prose only: safe, but cannot move prose into code.
- cook plus shared: more room, but every bundle rebuilds and every skill's
  tests gate each candidate; a shared change ripples to all skills.

## Consequences

- The generated command index and `references/commands.md` regenerate per
  candidate instead of failing the byte-exact check.
- A candidate that needs a shared change becomes a follow-up, not a silent
  reach.
- The token-budget guard measures `SKILL.md` before any path rewrite the
  overlay applies.
