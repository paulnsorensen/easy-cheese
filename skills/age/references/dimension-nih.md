# nih

Look for hand-rolled retry/validation/UUID/debounce/date-parse/argparse/deep-equality/sanitizer when an import exists. Look for in-project utility duplication.

| Base | Trigger |
| --- | --- |
| `high` | Assign `high` to reinvented logging, telemetry, or concurrency primitives that the project already wires, or to reinvented crypto |
| `medium` | Assign `medium` to reinvented retry, debounce, validation, or UUID |
| `low` | Assign `low` to a reinvented small utility that the stdlib already provides |

`structural` looks like: Other modules import a reinvented primitive. Replacing it later requires migrating every caller.

The diff can inherit an in-project helper or dependency that already performs this task. Check imports and the helper set before grading clean.

Use deslop for duplication inside the diff. Use security for crypto or sanitizer concerns. Use telemetry for custom logger concerns. Use efficiency for algorithm choice. Read the full rules in `dimension-boundaries.md`.

Nih has no default `blocker` row.

Recommendation shape: "Replace with `<existing-dep>.<fn>`" / "Use the stdlib `<fn>` instead of the local helper" / "Call the existing `<project-helper>` instead of re-implementing".
