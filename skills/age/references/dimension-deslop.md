# deslop

Look for dead code.
Look for an AI signature: a generic catch, an empty docstring, a "// TODO: implement" comment, or a placeholder such as "// in a real implementation".
Look for duplicated logic where a reusable helper exists.
Look for a vague or container-typed name such as `user_data_dictionary`.
Look for an abbreviated or single-letter identifier whose scope exceeds about ten lines or crosses a function boundary. A conventional short name used conventionally (`i` as a loop index, `db`, `ctx`) is exempt at any scope. Full-word identifiers speed defect finding by about 19% (Hofmeister et al., 2019). Lint coverage is partial: Ruff `E741`, pep8-naming `N8xx`; eslint `id-length`, `@typescript-eslint/naming-convention`.
Look for a reimplementation of an existing repository utility.
Look for a false module boundary, such as a one-function utility file or a class with no cohesion.
Look for a lint suppression (`# noqa`, `@ts-ignore`, `#[allow(...)]`, `//nolint`) that hides the real fix.
Look for an edge-case branch for an input that nobody can name.
Look for copied boilerplate and an abstraction with one consumer.
Look for test bloat, which includes a shallow near-duplicate test.
Look for partial shell strict mode: `set -e` without `-uo pipefail`.

Before you grade `deslop`, read the catalog of each language in the diff: `deslop-rust.md`, `deslop-typescript.md`, `deslop-python.md`, `deslop-shell.md`, or `deslop-go.md` (same directory). A catalog holds the patterns and the lint-rule mappings of one language.

| Base | Trigger |
| --- | --- |
| `high` | Assign `high` to large duplicated logic with diverging behavior or AI residue that actively misshapes flow |
| `medium` | Assign `medium` to a dead branch left "for reference", a duplicated small block, a committed "// TODO: implement", or an abbreviated or single-letter identifier whose scope exceeds about ten lines or crosses a function boundary |
| `low` | Assign `low` to a vague name or a single weak copy-paste |

`structural` looks like: A duplicated block spreads across modules. Each copy diverges and multiplies the eventual merge.

The diff can inherit duplicated logic or a dead branch that it copies or leaves beside its change. Read the surrounding block, not only the hunk.

Boundaries: `dimension-boundaries.md` owns every ownership rule. Read that table before you assign a dimension.

Deslop has no default `blocker` row.

Use one of these recommendation shapes:

- "Delete dead branch at <line>"
- "Reuse `<existing-helper>`"
- "Extract shared `<helper>` from the two near-duplicate blocks"
- "Rename `data` to `<noun>`"
- "Rename `<abbreviation>` to `<full-word-name>`"
- "Remove `<allow/noqa/ts-ignore>` and fix the underlying `<lint-rule>`"
- "Delete the placeholder comment at <line> and implement the real branch"
