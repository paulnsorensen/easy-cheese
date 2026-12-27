# telemetry

This dimension covers logging, metrics, and tracing hygiene. It checks presence: the path has instrumentation.
It checks shape: the instrumentation uses the correct structure, level, context, and cardinality. Non-interactive paths need real telemetry. Examples include servers, daemons, workers, and outbound calls. Interactive paths where the operator watches stdout do not need backend-shipped telemetry on the happy path. Keep secrets-in-logs under `security`. Keep hot-path log-volume cost under `efficiency`. Keep exceptions swallowed without handling under `correctness`.

| Base | Trigger |
| --- | --- |
| `blocker` | Assign `blocker` to silent failure on critical infrastructure (payments, auth, or irreversible side effects) when the operator has nothing to grep |
| `high` | Assign `high` to silent error branches on outbound calls to external services or an un-instrumented new handler on a non-interactive path |
| `medium` | Assign `medium` to a silent catch on a non-critical worker or an un-instrumented new background loop |
| `low` | Assign `low` to one missing structured field or a wrong level on a development path |

`structural` looks like: New code standardizes on a hand-rolled logging shape. Migrating to the real logger later touches every call site.

The diff can extend an inherited silent catch or un-instrumented loop in a touched module. Check the surrounding handler, not only the changed branch.

Look for silent error branches on non-interactive paths and outbound calls without observability. Look for silent daemons, workers, or schedulers. Look for missing request/response instrumentation. Look for hand-rolled logging infrastructure. Look for missing operational hygiene, including rotation/retention on new file logging. Look for unstructured or string-concatenated log messages, wrong log levels, double-logging, and errors logged without context. Look for missing correlation IDs or trace IDs.
Look for high-cardinality metric labels or span names.
Look for logs that act as metrics.
Look for `print()` or `console.log` in production.
Look for tests that assert log strings.
Look for unbounded list or object dumps in logs.

Use correctness for silent failures with no handling. Use security for secrets-in-logs. Use nih as the primary dimension for custom logger findings. Use assertions for log-string assertions. Read the full rules in `dimension-boundaries.md`.

Use one of these recommendation shapes:

- "Emit a structured error log (and a failure counter) in this catch block before re-raising"
- "Wrap the outbound `<call>` in a span and add a failure-counter metric"
- "Add startup + per-iteration logs to the `<worker>` loop with the failing item id on error"
- "Add entry/exit log + latency metric to the new `<handler>`"
- "Use the project's existing logger / standard `<stdlib-or-ecosystem-library>` instead of the hand-rolled `<class>`"
- "Configure rotation (size + age cap, retention policy) on the new file handler"
- "Read log path / level from project config instead of hardcoding"
- "Replace string-concat log with structured fields"
- "Demote to DEBUG (or drop)"
- "Log once at the boundary, not at every catch"
- "Add `exc_info=True` (or equivalent) to capture the stack"
- "Thread `trace_id` through the log context at the request boundary"
- "Move `<high-cardinality-attr>` from metric label to span attribute"
- "Emit a counter instead of grepping logs"
- "Replace `print()` with the project logger"
- "Assert on behavior, not on log text"
