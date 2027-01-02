# Start-when-ready dispatch on ten finished specs

Measured on 2026-12-29 with `scripts/planner_dispatch_replay.py`. The program is offline and calls no model.

## Result

The three pass marks hold. The first mark on planning quality failed, and the user changed it after that result.

AC-17: PASS: no waiting takes 88 time units and the optimum is 87 (1.1% more, limit 5%); 0 broken rules in 6010 checked runs.

AC-18: PASS: the mean total time is 102.9 without waiting and 113.6 with waves (9.4% shorter); no waiting is slower in 52 of 3000 runs.

AC-25: PASS: the new plans have 2 real planning defects and the older plans have 2.

The first form of AC-25 failed: the new plans break 29.0 historical prerequisites for each run, and the older plans break 5.6.

The time result is clear in this simulation. The planning result is weak: it is a tie, not a win, and it rests on one reviewer.

**The tie also depends on which older plans are used.** Pull request #1049 holds two later versions of them, and this evaluation uses version 4. With version 5, the older plans keep one known defect, so AC-25 would fail, 2 against 1. Version 5 also reverses three pairs that the reviewer judged only as version 4 plans them, so 1 is a count of known defects, not a full review. AC-17 and AC-18 pass with both versions. See [the other version of the older plans](#the-other-version-of-the-older-plans).

## What was compared

The input is ten specs, A to J, whose work is finished. They come from four public repositories and hold 141 acceptance criteria.

- An **older plan** is a frozen version 4 graph from [pull request #1049](https://github.com/paulnsorensen/easy-cheese/pull/1049#issuecomment-8181418803). Each criterion is one unit of work. The spec of this change uses version 4 in its own table, and the pull request advises against version 5, because it gives up parallel work and still forces wrong orders.
- A **new plan** comes from the new planner brief. The planner saw only the spec and the base commit. A unit of work is a curd, which can hold more than one criterion.
- The **wave** method starts a batch of four units at most and waits until all of them end. It is the reference of pull request #1049. It is not the method that Cook used before.
- The **no-waiting** method starts a unit when its dependencies ended and no excluded unit runs. The program calls the real scheduler, `next_ready`.

Both methods run four units at a time at most. A separate checker reads each no-waiting run and each wave run. It does not ask the scheduler.

## Time

The columns Optimum, No waiting and Waves use one time unit for each criterion. OR-Tools 9.15 proved each optimum in a manual run. The other columns use 300 frozen sets of random durations for each spec. The durations come from a lognormal distribution with a median of 1 and a sigma of 0.5, from Python's `random.Random(5)`, so the time saved depends on that spread.

| Spec | Criteria | Optimum | No waiting | Waves | Mean time saved | Range | Runs that are slower |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | 21 | 7 | 7 | 7 | 24.5% | 2.3% to 46.8% | 0 |
| B | 6 | 5 | 5 | 5 | 0.0% | 0.0% to 0.0% | 0 |
| C | 7 | 7 | 7 | 7 | 0.0% | 0.0% to 0.0% | 0 |
| D | 18 | 9 | 9 | 9 | 14.2% | 0.0% to 34.4% | 0 |
| E | 12 | 6 | 6 | 6 | 16.4% | 0.0% to 38.3% | 0 |
| F | 16 | 11 | 11 | 11 | 4.7% | -9.8% to 31.8% | 50 |
| G | 13 | 10 | 11 | 11 | 5.7% | 0.0% to 19.1% | 0 |
| H | 20 | 14 | 14 | 14 | 8.7% | -1.7% to 26.1% | 2 |
| I | 10 | 6 | 6 | 6 | 8.3% | 0.0% to 28.4% | 0 |
| J | 18 | 12 | 12 | 12 | 7.5% | 0.0% to 19.6% | 0 |

With equal durations, both methods take 88 time units. Against this wave reference, the gain comes only from durations that differ. B and C gain nothing, because their graphs leave almost no work to run together.

### Cook's old method

Cook used dependency levels before this change. It ran at most four units of one level, and it started the next level only when the whole level ended. It did not know about exclusions. A separate calculation, which the script does not print, gives these results for the same version 4 graphs:

| Method | Equal durations | Mean time | Overlapping co-writes |
| --- | --- | --- | --- |
| No waiting | 88 | 102.9 | 12.5 |
| Wave reference | 88 | 113.6 | 6.0 |
| Cook's levels, exclusions obeyed | 106 | about 125 | 6 to 7 |
| Cook's levels as released, exclusions ignored | 63 | 86.0 | 57.3 |

The values in the third row change a little with the order in which ready units start. Under equal rules, no waiting is about 18% shorter than Cook's levels. The released method is faster than no waiting only because it lets excluded units run together.

### The other version of the older plans

Version 5 adds an order inside each group of criteria that write the same code. The script does not use it. A separate calculation gives these results:

| Measure | Version 4 (used) | Version 5 |
| --- | --- | --- |
| Dependencies | 175 | 273 |
| No waiting / optimum, equal durations | 88 / 87 | 111 / 111 |
| Mean time, no waiting / waves | 102.9 / 113.6 | 127.1 / 133.8 |
| Mean time saved | 9.4% | 5.0% |
| Runs that are slower | 52 of 3000 | 0 of 3000 |
| Historical prerequisites not ordered as in history | 7 | 5 |
| Known planning defects | 2 | 1 |

Version 5 puts AC-8 before AC-13 in E, so that defect is gone. The defect in J stays. The five pairs are part of the seven that the reviewer read. In three of them, version 4 only stops the two units from running together, and version 5 forces the reverse order: AC-13 before AC-7 in E, AC-6 before AC-3 in G, and AC-8 before AC-7 in J. Nobody reviewed these three pairs in their reversed form.

## Planning quality

### The mark changed after the first result

The first form of AC-25 asked that the new plans break no more historical prerequisites than the older plans. It failed, 29.0 against 5.6 for each run.

The user then chose a new mark: count real planning defects, not each difference from the order in which the work was built. The reason is that a historical order is not proof of a need. A plan can add a part in one curd and join it to the rest in a later one.

This change came after the result was known. Read the pass with that in mind.

### The four defects

One agent read each historical prerequisite that a plan does not order, 33 for the new plans and 7 for the older ones. It found two defects in each set.

| Plans | Spec | Prerequisite | Defect | Confidence |
| --- | --- | --- | --- | --- |
| New | C | AC-4 before AC-5 | The curd for the left table of contents does not depend on the flat sidebar. If it runs first, the sidebar still holds collapsed groups and the curd's own check fails. | The firmest of the four |
| New | J | AC-17 before AC-14 | Protection must return when a replacement helper is ready. The replacement always runs later, and no check stops the supervisor after a replacement is ready. | Low |
| Older | E | AC-8 before AC-13 | The spec sets a 15-minute interval only after a rescan requests work. The plan can set the interval first. | Medium |
| Older | J | AC-16 before AC-18 | AC-18 needs the automatic replacement of AC-16, but the plan runs AC-16 later. | Low |

The margin is zero, so one different verdict can turn the result:

- The reviewer changed the J verdict of the new plans in a second pass. The first verdict was late integration.
- The merged result is probably right in all four cases.
- If only a failed check counts as a defect, the result is 1 against 1.
- The new plans leave 33 prerequisites without an order, and the older plans leave 7.
- With the version 5 graphs of pull request #1049, the older plans keep one known defect, and the mark would fail, 2 against 1.
- For 8 of the 18 sound pairs in the new plans, no check covers the joined behaviour.

### Comparison

| Count in the plans | Older plans | New plans |
| --- | --- | --- |
| Units of work | 141 | 86 |
| Dependencies | 175 | 70 |
| Exclusions | 514 | 66 |
| Source files not read by symbol | not recorded | 50 |
| Historical prerequisites | 103 | 103 |
| - inside one unit | 0 | 30 |
| - between units, not ordered by the plan | 7 | 33 |
| -- real planning defect | 2 | 2 |
| -- late integration | 1 | 13 |
| -- sound | 4 | 18 |
| -- no check covers the joined behaviour | 0 | 8 |
| Historical co-write pairs | 387 | 387 |
| - inside one unit | 0 | 84 |
| - free to run together, criterion pairs | 34 | 85 |
| - free to run together, unit pairs | 34 | 27 |

| Mean for each run, sum of ten specs | Older plans, waves | Older plans, no waiting | New plans, no waiting |
| --- | --- | --- | --- |
| Total time | 113.6 | 102.9 | 92.9 |
| Broken prerequisites, criterion pairs | 6.0 | 5.6 | 29.0 |
| Broken prerequisites, unit pairs | 6.0 | 5.6 | 18.0 |
| Overlapping co-writes, criterion pairs | 6.0 | 12.5 | 57.7 |
| Overlapping co-writes, unit pairs | 6.0 | 12.5 | 15.3 |

No waiting doubles the overlapping co-writes of the older plans, from 6.0 to 12.5 for each run. That is a cost of the method.

The counts of the two plan sets are not like for like, because the older plans plan criteria and the new ones plan curds. One pair of curds can hold many pairs of criteria.

## Edits that no curd declared

A symbol here is an existing Python function, class or value outside the tests that the finished work changed or removed. A curd declares a symbol when it names the symbol, a class around it, or the whole file.

The history data comes from one earlier comparison of the source text at the base commit and at the finished commit of each spec, with the source reader of this repository. It compares text, so a changed comment counts as a changed symbol. The caller lists come from one run of `plan-view` for each plan on a copy of its base commit. The script reads the frozen results and does not make them again.

| Spec | Changed symbols | No curd declares it | - of these, removed | Source callers listed | Missed edits that the list shows | Symbols tied to a curd | Undeclared overlaps | - curd pairs |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | 70 | 32 | 17 | 37 | 7 | 41 | 0 | 0 |
| B | 31 | 4 | 0 | 7 | 0 | 28 | 0 | 0 |
| C | 9 | 4 | 2 | 1 | 0 | 5 | 0 | 0 |
| D | 27 | 1 | 1 | 14 | 0 | 26 | 0 | 0 |
| F | 23 | 15 | 10 | 6 | 2 | 8 | 0 | 0 |
| G | 20 | 4 | 0 | 10 | 0 | 16 | 0 | 0 |
| H | 63 | 40 | 16 | 6 | 4 | 23 | 0 | 0 |
| J | 170 | 97 | 38 | 22 | 9 | 75 | 0 | 0 |
| Sum | 413 | 197 | 84 | 103 | 22 | 222 | 0 | 0 |

The caller lists also name 1009 callers in tests.

Spec E is Rust, which the host does not read by symbol: the finished work changed 17 source files, and no curd claims 6 of them.

Spec I is Rust, which the host does not read by symbol: the finished work changed 22 source files, and no curd claims 3 of them.

### The caller list

The caller list of the plan view shows 22 of the 197 missed edits. It names 103 source callers, and the finished work did not change the other 81. The spec says to remove the list if it finds no missed edit. It found some, so that rule does not apply.

A missed edit is not always a planning error. The finished work can include a refactor that the spec did not ask for, and 84 of the 197 symbols were removed, renamed or moved.

### Undeclared overlaps are an estimate

The history does not say which curd made which edit. The program ties a changed symbol to a curd in two cases:

1. The curd declares the symbol.
2. The curd adds a new name, and only the finished form of the symbol uses that name.

An undeclared overlap is a symbol that is tied to two curds that can run together, when at least one of them does not declare it.

The estimate is zero, but zero is not proof that no such overlap exists. The method cannot tie 191 of the 413 symbols to any curd. The plans for E, F, G and I declare no new symbol name, so the second case never applies to them.

The historical co-writes give a wider view: the new plans leave 27 pairs of curds free that the history wrote together. The reviewer looked at the pairs in F, H and J:

- In H, two curds that can run together both declare the test helper `_approvals`. This is not a missing exclusion. The contract (F-5, AC-20, AD-5) records no exclusion for tests and leaves such an overlap to the merge.
- In F, one overlap is likely, on `SearchPhase.__init__`, which neither curd declares.
- In J, one overlap is possible, on `Executor.force_stop_run`.

## Limits

- All times are simulated. No agent built anything in this evaluation.
- The historical labels are the order in which the work was built, and which criteria wrote the same code. They are not proof of a need.
- One agent made the review by reading. It ran no code, no test and no build.
- The reviewer knew which plan set was which.
- The older plans state no check, so the reviewer used the text of the spec as their check.
- The reviewer names AC-4 before AC-11 in D as the weakest `sound` verdict of the new plans. If that one verdict changes to a defect, AC-25 fails.
- Planning was one run for each spec. A second run can give other plans. A needed its one allowed retry.
- The planner could see hints in some specs. A groups its design in six parts, E mentions five units, and J mentions an earlier plan with four curds. The spec of I was updated after its work was built.
- C had no criterion numbers, so its numbers follow the order of the text.
- A curd takes the sum of the times of its criteria. A curd without a numbered criterion takes 0.2.
- The tests derive each saved plan again from the saved planner reply. They use frozen facts about the base code, not the ten checkouts.

## Regression cases for the 40 reviews

Run `pytest -q tests/python/test_planner_dispatch_replay.py -k reviewed_discrepancy` to check each reviewed pair. For one case, use `-k new-C-AC4-AC5`. The tests keep the 4 defect, 14 late integration and 22 sound verdicts separate. Eight sound pairs lack a check of the joined behaviour.

Each case finishes the work that does not need either curd, then asks Cook's scheduler what can start. A free pair can start together. An exclusion permits either order but only one start. A reversed dependency forces the second curd to start first. The replay refuses to use a review if that relation changes.

The verdicts belong to these plans, not to all ways to split the specs. The tests do not ask a new planner or repeat the review. The sidebar case also checks that Mold reports the missing input in the saved plan.

## Run it again

```sh
uv run --no-project --with-requirements requirements/runtime.txt python3 scripts/planner_dispatch_replay.py
```

The exit status is 1 when a mark fails. CI does not install OR-Tools, so it skips the test that compares the frozen optimums with the referee. Only a manual run proves them. To do that, install OR-Tools for that one run:

```sh
uv run --no-project --python 3.12 --with-requirements requirements/runtime.txt \
  --with ortools==9.15.6755 python3 scripts/planner_dispatch_replay.py --check-optimums
```

The frozen input is in `tests/fixtures/planner_ten_specs`.
