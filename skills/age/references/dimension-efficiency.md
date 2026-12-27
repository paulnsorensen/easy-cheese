# efficiency

Look for unnecessary work, missed concurrency, hot-path bloat, and no-op updates. Look for TOCTOU pre-checks and memory leaks. Look for long-lived objects built from closures that capture the enclosing scope. Such captures keep the whole scope alive. Prefer a type that copies only the fields it needs. Look for overly broad reads.

| Base | Trigger |
| --- | --- |
| `blocker` | Assign `blocker` to an unbounded cache or queue, a listener or timer leak, or retained references after teardown. Use it for anything that grows without bound in a long-running process. |
| `high` | Assign `high` to blocking work on a per-request, startup, or per-render path, or N+1 work on a high-traffic endpoint |
| `medium` | Assign `medium` to N+1 work on a moderate endpoint or redundant compute in a non-hot loop |
| `low` | Assign `low` to redundant compute outside hot paths |

`structural` looks like: An unbounded structure runs on a long-running path. Retained references accumulate as callers grow.

The diff can trigger an inherited N+1, unbounded structure, or hot-path cost. Check whether the changed path runs hot or long-running before grading clean.

Use nih when an import exists for the task. Use correctness for TOCTOU wrong-data claims. Use complexity for cache decisions. Read the full rules in `dimension-boundaries.md`.

Use one of these recommendation shapes:

- "Hoist `<call>` out of the loop"
- "Run `<a>` and `<b>` in parallel with `Promise.all` (or equivalent)"
- "Guard the store write on a value change"
- "Drop the existence pre-check; handle the error from `<op>` instead"
- "Bound `<structure>` or add cleanup on `<teardown>`"
- "Read only the needed range/columns"
