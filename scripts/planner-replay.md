# Can we split work by symbol without guessing the order?

**Verify proposed writes before scheduling.** A perfect scheduler cannot recover a missing write.
On the same predictions, replacing the file-owner plan with atomic groups, derived dependencies and symbol conflicts cut simulated cost from 11 to 6.
But eight of ten schedules built from blind predictions put two historical writers of the same symbol in one wave.
This is an offline experiment, not a change to Mold, Cook, or the one-owner-per-path contract.

## Replay

Run from the checkout root with Python 3.12. The default run needs no index, Git history, model or network.
The optional command installs OR-Tools in an isolated environment, not in any skill.

```sh
python3.12 scripts/planner_replay.py
uv run --no-project --python 3.12 --with ortools==9.15.6755 scripts/planner_replay.py --oracle
```

To collect a new prediction, give a fresh planner **only** the output of the first command below.
Use one of `model`, `imports`, `graph`, `ckb`, `both`. Feed its JSON array to the second command on stdin.
Do not show it this report or the [fixture](../tests/fixtures/planner_replay.json). The fixture includes the answers and labels.

```sh
python3.12 scripts/planner_replay.py --packet graph
python3.12 scripts/planner_replay.py --answer
```

## 1. Blind discovery

Two fresh Sol planner runs per arm saw the same 11 criteria and 384 top-level Python functions and classes.
The catalogue comes from `ff7509bc` (before both patches), sorted by path then source order in Wheypoint modules and selected schema declarations.
Each criterion allowed zero to five distinct IDs and up to five optional hints. No function bodies, tests, new definitions or commit membership.
This fixes the candidate budget, not the token count. The two slices are from **one** spec, not independent samples.

| Hints | Matched / proposed, both runs | Criteria hit, runs 1 / 2 | Identical sets / 11 | Cost, runs 1 / 2 | Runs with collisions |
| --- | ---: | ---: | ---: | ---: | ---: |
| None | 53 / 70 | 10 / 10 | 7 | 7 / 6 | 0 |
| Imports | 43 / 65 | 8 / 10 | 3 | 7 / 7 | 2 |
| code-review-graph | 46 / 71 | 10 / 11 | 4 | 7 / 6 | 2 |
| CKB Standard | 51 / 70 | 10 / 10 | 6 | 6 / 6 | 2 |
| Both graphs | 43 / 72 | 10 / 10 | 5 | 7 / 6 | 2 |

There are 38 hand-attributed (criterion, existing symbol) labels per run, 76 across two runs.
A hit means at least one matched site, not a complete implementation. Some criteria have more than five labels.
Inspect `missed_sites` and `unobserved_sites` in criterion order: history is one implementation, not proof that other edits are wrong.
The import heuristic ranks imported names by shared words then importing file count.
Both graphs indexed the pre-change snapshot of `ff7509bc` (filtered tree `c9ea3318`), not the [probe implementation](https://github.com/paulnsorensen/easy-cheese/pull/999) commit `d45a8553`.
We filtered their frozen top five to catalogue IDs without backfill (code-review-graph 2.4.0.1, CKB 9.4.0, scip-python 0.6.8).
The combined arm interleaves unique IDs, graph first. It differs from the graph arm on just one row.
These results do not establish a backend winner.

## 2. From edits to a plan

A separate blind planner named atomic pairs and matching provided and needed facts. We kept only consumed facts and held them fixed across runs.
Union-find joins **only** atomic pairs (1 with 3, 4 with 5). Each group uses its smallest criterion ID.
A unique provider precedes each external consumer. Missing or duplicate providers and cycles fail the run.
Shared symbol IDs instead create undirected conflicts. For example, AC-2 and AC-6 both changed `projection.py::_body` (207).
They cannot run together, but neither requires the other. No model supplies an order to the proposed planner.

The planner also predicted `field:superseded_by` was new. It already existed on `ProtectedEntry`.
The replay preserves that mistake as an extra 4 → 6 dependency, even with perfect edit labels.
Check declarations against the base as well as verifying write sites.

## 3. Historical replay

**Wheypoint.** Compare `ff7509bc..26a103ed` (AC-1–6) and `26a103ed..9cc984a5` (AC-7–11).
We attributed changed definitions to individual requirements by reading the patches.
For example, AC-3 counts the optional schema fields on `WheypointRecord`; AC-5 counts the existing `overlay` caller of a new helper.
The reference order covers stamp use and compatibility, the supersession refusal, owner rendering and filtering, and directive scope rendering.
`current` is a separate blind planner following the [current ownership rule](../src/easy_cheese/skills/mold/planner_brief.py), reduced to one owner per criterion.
It is not an invocation of the live workflow. `current/derived` reuses its exact guesses with the new rules.
`history` follows the two actual commit groups in order. `labelled` gives the proposed planner the observed sites as a control.

| Plan | Groups | Cost | Pairs forced into one group or order without matching evidence |
| --- | ---: | ---: | ---: |
| Current-rule baseline | 2 | 11 | 36 |
| Same guesses, derived plan | 9 | 6 | 3 |
| Historical commits | 2 | 11 | 36 |
| Labelled writes, derived plan | 9 | 6 | 3 |

**Enforceable skill boundaries.** A second, hindsight-only check compares the stored plan's ten direct edges among six matched branches with facts extracted from their patches.
In ID order: contracts `40c5ba92..4f8e349a`, runtime `40c5ba92..b7c34051`, commands `56616b3e..d7317486`,
Mold `7e62630a..215bf9a2`, Cook `215bf9a2..dd040114`, legacy `215bf9a2..574127eb`.
Imports of new names and writes to a newly created file give a cost of 3 versus 5 for the stored order.
The reduced conflict probe tracks `publish` and `accept` in `shared/publication.py`.
It misses the shared `__all__` edit in Cook and legacy. That is a real overlap, not proof of a textual merge conflict.
This check measures neither blind discovery nor the whole original plan.

**Reading the JSON.** Order metrics compare reachability after grouping. A missed conflict is a missing explicit exclusion, even when an order keeps the writers apart.
`parallel_collisions` lists pairs of groups in one wave that share at least one observed write.
`unsupported_serial_pairs` counts original pairs forced together or ordered without a reference dependency or shared write, not arbitrary tie breaks.
Stability compares predictions as sets, changes to co-write pairs and the actual waves.

The scheduler takes ready groups in ID order, at most four per wave. The next wave waits for all four or fewer to finish.
Each original item costs one unit; the longest group determines wave cost. This estimates neither wall time nor token cost.
The optional oracle sends one unit of minimum-cost flow through all legal completed-group subsets.
Each arc represents a full or partial wave. This exponential reference is only for small fixtures.
All 16 schedules matched their constrained minimum here. That does not make an incomplete conflict graph safe.
