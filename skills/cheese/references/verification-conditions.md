# Verification conditions

Culture, Mold, Cook, and Pasteurize answer one question when they come up with work, while the work can still change:

> What must be true for me to verify this claim and this behavior 100%?

Start from full proof and work backward.
An agent that starts from the checks it can already run builds first, and learns too late that no check reaches the claim.
Write the answer in a `Proof:` block before the next artifact: no block, no recommendation, spec, loop, or code.
Make each condition checkable. Work the answer out yourself. It is not a question for someone else.

## Answer it

1. **State the claim** as what a person can observe when the work is done.
   Keep its strong words. "Never", "every", and "faster" each need their own proof.
2. **List the conditions** that would leave no doubt. Keep only the ones that this claim needs:
   - **Reach** — the check runs the real entrypoint and crosses each real boundary.
   - **Input** — the data, the state, or the failure that the claim covers is available.
   - **Oracle** — something other than the new code says what the right result is.
   - **Detection** — the check fails when the behavior is absent or wrong.
   - **Access** — the run has the environment, credentials, and permission that it needs.
3. **Give each condition one state.** Look before you answer: a condition that nobody checked does not hold.

| State | Meaning | Action |
| --- | --- | --- |
| `holds` | It is true now. | Cite the file, command, or source. |
| `make true` | It is false or unchecked, and work can change that. | Put the work in the plan, before the behavior that it proves: a fixture, a test seam, a baseline measurement, a probe. |
| `cannot` | Nothing in reach makes it true. | Say what stays unproven, and reduce the claim to what the check will show. |

## Let the answer change the work

- When two options meet the goal, prefer the one that leaves fewer `cannot` conditions.
- When only the user can supply a condition, such as an account, a data sample, or a permission, name it. Mold and Culture ask for it as a normal question. Cook continues with the reduced claim and reports it.
- Work that makes a condition true can add scope, a dependency, or a public surface. Then it is a scope choice, and the user owns it.
- Do not reach 100% by weakening the claim in silence. Show the original claim beside the reduced one.

## Check the block again before you claim it

Before you say that something is done, fixed, or true, read the block again.
Check each condition against the request, the spec, or the source, and look for evidence against it.
Report each condition that does not hold.

## The block

```text
Proof: <the claim, as a person observes it>
- check: <the command or action that shows it>
- holds: <condition> (<evidence>)
- make true: <condition> (<the work that makes it true>)
- cannot: <condition> (unproven: <what stays unproven>; reduced claim: <what the check shows>)
```

Use one line for each condition, and omit a state that has none.
When every condition holds, print one line. Repeat `holds: <condition> (<evidence>)` for each checked condition: `Proof: <claim>; check: <command>; holds: <condition> (<evidence>); ...`.
Most small changes need only that line.

## Where the block goes

| Skill | The block comes before | Where it lands |
| --- | --- | --- |
| Culture | the recommendation | The reply, and `proof` in `handoff_context`. Internal mode returns it with the decision and prints nothing. |
| Mold | the first fork question, then the saved spec | The ledger, then under the table in `## Acceptance demonstration`. When that section is `n/a: <reason>`, the block goes at the end of `## Acceptance`. Each `make true` becomes an acceptance criterion or a curd. Each `cannot` also goes to `## Risks`. |
| Cook | the first edit | `.cheese/proof/<slug>.md`. The package report says how each condition ended. |
| Pasteurize | the feedback loop | `.cheese/proof/<slug>.md`, then the report. The loop makes the `make true` conditions true. |

A later phase starts from the block that it receives. It checks each state again and does not drop a condition in silence.

## Example

The request is "retry the upload, so that a dropped connection never loses a file". The tests mock the storage client.

Without the question, the agent adds a retry, the mocked test passes, and the report says that uploads survive a dropped connection.
With the question, the plan changes before any code:

```text
Proof: a dropped connection never loses a file
- check: python3 -m pytest tests/test_upload_drop.py
- make true: the check drops a real connection in the middle of an upload (add a local server that closes the socket)
- make true: the check fails without the retry (run it on the base commit)
- cannot: the production storage service behaves like the local server (unproven: its limits and timeouts; reduced claim: the client resends the full file after a drop)
```
