# ADR: Cook starts each curd as soon as it can run

Status: accepted (2026-12-29).

## Context

Cook ran the curds of a plan in waves.
It started up to four ready curds, waited for all of them, merged them, and then started the next wave.
One slow curd therefore held back curds that did not need it.

The host now derives the order of a plan from the names that each curd writes, provides and needs.[^derived]
It therefore knows which curds need another curd, and which two curds must not run together.

A simulation used the version 4 plans for ten specs from [PR #1049](https://github.com/paulnsorensen/easy-cheese/pull/1049), with 300 runs per spec and up to four curds at a time.[^spec]
The wave reference respects exclusions. Released Cook ignored them: it ran faster (86.0 time units versus 102.9 for ready dispatch) but allowed more overlapping edits (57.3 versus 12.5).

| Measure | Waves | No waiting |
|---|---|---|
| Mean elapsed time | base | 9% shorter (0% to 25% by spec) |
| Runs that were slower | - | 52 of 3,000 |
| Unpredicted edits of the same place, for ten specs | 6.0 | 12.5 |
| Broken prerequisites, for ten specs | 6.0 | 5.6 |

## Decision

When a curd ends, Cook merges it and at once starts every curd that can now run, up to four.[^engine]
The order is the longest remaining chain, then the most exclusions, then plan order.

When the spec lands the plan as a stack, two curds that write one name run in layer order.
The upper curd waits for the merge of the lower one, because the lower pull request must not hold code of the upper one.
Cook refuses a plan whose shape puts two such curds in pull requests side by side.[^landing]
It also refuses a dependency between two such pull requests, because neither one holds the code of the other.
This covers declared names only. An undeclared overlap can still put the layers in the wrong order, and Plate then publishes one pull request and says why.

The method doubles the unpredicted edits of the same place, so one merge turn guards each merge.[^guard]
One curd at a time goes through these steps:

1. Compare what the curd changed with what the other curds declared or changed.
2. Combine it with the merged code, in the worktree of the curd.
3. Run the checks of the curd on the combined code.
4. Compare again, because another curd can start or change code during the checks. Then merge it.

An undeclared change of a shared name, or a failed check, sends the curd back to start again from the merged code.
One refusal names every shared name and every curd that shares one, and the curd waits for all of them.
For the rest of the run, each curd that a refusal names counts as a writer of the shared name.
Two writers of one name do not run together, and the comparison sees the name as a claim of each other curd.
The refusal does not declare the name for the curd in the merge turn. Only the approved plan does that, so two curds that one refusal names are still compared.
Two reworks are automatic. The third refusal stops the curd, and Cook asks the user.

A host that cannot learn that one sub-agent ended uses waves.
A host that cannot work in parallel runs one curd at a time.
Both say so once.[^prose]

## Alternatives

- Keep the waves. This has fewer unpredicted overlaps, but every curd waits for the slowest curd of its wave.
- Start curds without waiting and without a guard. This is simple, but two curds can silently undo each other's work.
- Ask the user at the first refusal. This stops a run for a problem that one more attempt can fix.

## Consequences

The numbers above are simulated only.
Nobody has measured the elapsed time with real sub-agents, or how often a rework succeeds.
The 9% leaves out the cost of reworks. One curd can use up to three full attempts.

A rework can hide a fault in the curd that merged first, so the outcome lists every rework.

The run journal also holds the start, merge and rework events, and its own digest.
The journal is written before the checkpoint manifest, so a crash between the two writes does not end the run.
A run with curd checkouts that an older version started has no events, so it cannot resume; start a fresh run.
A run in a shared checkout that an older version started can resume.

The journal names a merge before it starts.
If a merge changes the shared checkout and then fails, the next resume stops and names the commit to return to.
A merge gets its record only when the shared checkout holds the same files as the worktree of the curd.
The result of each check in a merge turn is saved, and the refusal links to it.

A host must now supply `combine` and `restart`, and a check of each curd, when it gives each curd its own checkout.
Nothing in this repository calls `execute_bound_plan`; the host does. The Cook text and the engine must therefore change together.

## Related records

- [The planner owns semantic decomposition](./workflow-contract-milknado-seam-003.md)
- [Size heuristics decide cook's shape](./deterministic-fanout-sizing-005.md)

[^derived]: `src/easy_cheese_schemas/derivation.py`; `src/easy_cheese/shared/source_facts.py`
[^spec]: `docs/research/ready-dispatch-evaluation.md` §§ Time and Planning quality.
[^engine]: `src/easy_cheese/shared/fanout/scheduler.py` `next_ready`; `src/easy_cheese/shared/fanout/run_fan.py`; `tests/python/test_ready_dispatch_acceptance.py`
[^guard]: `src/easy_cheese/shared/fanout/merge_guard.py`; `src/easy_cheese/skills/cook/preparation/fan_execute.py` `CurdCheckouts`; `tests/python/test_cook_parallel_waves.py`
[^prose]: `skills/cook/references/fan-pathway.md` § Ready dispatch and § Merge turn
[^landing]: `src/easy_cheese_schemas/contracts.py` `landing_layer_errors`; `src/easy_cheese/shared/fanout/scheduler.py` `_below`

_Source: branch `paulnsorensen/curd-planner-ready-dispatch`; `src/easy_cheese/shared/fanout/`, `src/easy_cheese/skills/cook/preparation/fan_execute.py`, `skills/cook/references/fan-pathway.md` · Updated: 2026-12-30_
