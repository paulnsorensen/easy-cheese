# assertions

Look for existence assertions instead of equality, catch-any-error, no-crash-as-success, mocked SUT, and time/random/external coupling.

| Base | Trigger |
| --- | --- |
| `blocker` | Assign `blocker` when the test mocks the SUT or asserts the bug as correct behaviour |
| `high` | Assign `high` when the test passes even though the implementation is wrong (no-crash-as-success) |
| `medium` | Assign `medium` when the test catches generic `Exception` or depends on time/random without bounding |
| `low` | Assign `low` to `toBeDefined` when equality is one line away (`assert x is not None` when `assert x == <expected>` is one line away) |

`structural` looks like: A test mocks the system under test or uses a weak harness. Other tests copy that pattern.

A touched-but-unmodified test can inherit a weak assertion that the diff's behaviour change leaves under-covering. Read the touched test bodies, not only the diff hunks.

Use deslop for generic catches in production when the claim concerns residue. Use correctness when the claim concerns a swallowed failure. Use telemetry when the claim concerns missing observability. Use telemetry for assertions on log strings. Read the full rules in `dimension-boundaries.md`.

Recommendation shape: "Replace `toBeTruthy` with `toEqual(<expected>)`" / "Catch `<specific-error>` not `Exception`" / "Replace `assert result` with `assert result == <expected>`" / "Catch `<SpecificError>`, not bare `except:` / `except Exception`".
