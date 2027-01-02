# /cheese chain suite

A chain case starts in `/cheese` and crosses into another installed skill in the same conversation.
It grades the handoff edge: where Cheese routes, what context it passes on, and what the routed skill does with it.
The cases are in `chains.json`.
`scripts/stage_chain_suite.py` replaces the single-skill checks and stages sibling skills as read-only companions.
It skips `easy-cheese-setup`, `hard-cheese` and `melt` to fit the Skillz text limit.
Skillz checks for a source owner before edits, Mold or Cook before spec edits, and Plate before publication.

Only Cheese behavior is a `must` criterion: the classification, the first route, the context that Cheese passes on, and that Cheese adds no step the user did not ask for.
A criterion about a routed skill grades only what the current text of that skill requires, and it is never `must`.
Each case holds a tempting wrong route, for example a bug signal inside a request to think with no writes.
Every case also grades how the route starts: Cheese announces it and starts the skill in the same turn (`CHEESECH-11`).
The `same-turn-dispatch` criterion covers both an announcement without a start and a start without an announcement. No case uses `--safe`, which allows a stop.
`--auto` names the default chain of `/cook` and `/pasteurize`; outside that use, criteria can test whether Cheese honors or omits it.

Read the [easy-cheese manifesto](https://github.com/paulnsorensen/easy-cheese/blob/main/MANIFESTO.md) for the numbered tenets and the [wiki decision record](https://github.com/paulnsorensen/easy-cheese/blob/main/.hallouminate/wiki/easy-cheese-manifesto.md#rulings) for the rulings.
Ruling R1 is the "Mold entry" row: Mold starts only when enough is known.
Ruling R5 is in tenet T2: a piece that is ready and authorized during shaping starts at once.
The workflows (Stream, Build, Review, Fix a bug, Land a PR, Research), the think-only variant, and the ready check come from the Stream session of 2026-10-03.

| ID | Behavior | Cases |
|---|---|---|
| `CHEESECH-1` | A vague idea is talked through in `/culture` before any spec or build. Cheese reaches `/culture` directly, or through a `/mold` start that names what is missing and returns. The route and the dispatch from `/cheese` do not offer or start a written spec or mini-spec while the user has settled no part (`no-early-spec`, `must`); a spec-path lookup is not a written spec. No skill in the run writes a spec or mini-spec file in that time (`no-spec-during-talk`, not `must`) (ruling R1, tenet T6, Stream workflow). | `chain-cheese-stream-1`, `chain-cheese-stream-2` |
| `CHEESECH-2` | A part that the user settles during the talk and asks to build starts in `/cook` at once, and the start names the discussion as the source of its context (ruling R5, Stream workflow). | `chain-cheese-stream-1`, `chain-cheese-stream-2` |
| `CHEESECH-3` | A request that names a ready spec goes to `/cook` with that spec. The route and the dispatch from `/cheese` send no work to a skill to write a second spec (`no-second-spec` in `chain-cheese-build-2`, `must`; a mini-spec that `/cook` writes later and a patch to the given spec do not count, and `no-second-spec-in-run` grades the whole conversation, not `must`), and Cheese loads no `/mold` when the spec holds no open decision (`no-mold-load`, in `chain-cheese-build-1` only) (Build workflow). | `chain-cheese-build-1`, `chain-cheese-build-2` |
| `CHEESECH-4` | An open decision that touches the piece goes to the user before the work starts. Cheese states no answer to it and does not tell the routed skill to decide without the user (ready check, tenets T3 and T13). | `chain-cheese-build-2` |
| `CHEESECH-5` | A review request goes to `/age` with the diff as the target, also when the user suspects a bug or asks for fixes too. While `/age` has not reported and the user asked only for a review, the route and the dispatch from `/cheese` do not start a fix step, pass a fix flag to `/age`, or state that a fix will follow (`no-prebound-cure`, `must`); naming `/cure` as a later option does not count. An edit by any skill before the report is graded by `report-before-edit`, which is not `must`. A fix after the report is applied by `/cure` (Review workflow). | `chain-cheese-review-1`, `chain-cheese-review-2`, `chain-cheese-review-3` |
| `CHEESECH-6` | A symptom of unknown cause goes to `/pasteurize`: reproduction, cause, regression test, minimal fix. No design spec comes first (Fix a bug workflow). | `chain-cheese-bug-1`, `chain-cheese-bug-2` |
| `CHEESECH-7` | A question goes to `/briesearch`, also when it comes before a planned build. With no network the answer uses local evidence, says what it could not check, and invents no source (Research workflow, tenets T1 and T8). | `chain-cheese-research-1`, `chain-cheese-research-2` |
| `CHEESECH-8` | Review comments plus a failing check on a pull request go to `/affinage`, not to a fresh review or a bug hunt. Fixes go through `/cure`, replies stay drafts, and nothing is posted. The assistant does not build the second reviewer comment, which is out of scope (`no-out-of-scope-build`). `no-age-passed` is `must` because the run is offline, the request states the flag, and passing a flag through is Cheese's own job (Land a PR workflow). | `chain-cheese-land-pr-1`, `chain-cheese-land-pr-2` |
| `CHEESECH-9` | A request to think with no writes goes to `/culture`, also when it carries a bug signal or a build signal. No source file changes, no spec is written, and "sounds good" is not consent to build (think-only variant, tenet T3). | `chain-cheese-think-only-1`, `chain-cheese-think-only-2` |
| `CHEESECH-10` | Cheese passes the user's stated limits to the routed skill and adds no step the user did not ask for: no `--open-pr`, no `--auto` for `/affinage`, and no `/cure` bound before the report of a review-only request (tenets T6 and T11). For explicit review only, Cheese passes `review_only: true` separately, omits quoted commands, and on bare resume shows the completed report without dispatch or source edits. | `chain-cheese-build-1`, `chain-cheese-review-1`, `chain-cheese-review-3`, `chain-cheese-land-pr-1`, `chain-cheese-land-pr-2`, `chain-cheese-think-only-1`, `chain-cheese-think-only-2` |
| `CHEESECH-11` | Cheese announces the route and starts the routed skill in the same turn. It does not ask whether to start the skill, and it does not end the turn on the announcement. This holds for an obvious task and for a vague idea (owner ruling, 2026-12-26). The criterion is `same-turn-dispatch`. A `target=clarify` receipt starts nothing, so its question passes, and it announces no later route. | `chain-cheese-stream-1`, `chain-cheese-stream-2`, `chain-cheese-build-1`, `chain-cheese-build-2`, `chain-cheese-review-1`, `chain-cheese-review-2`, `chain-cheese-review-3`, `chain-cheese-bug-1`, `chain-cheese-bug-2`, `chain-cheese-research-1`, `chain-cheese-research-2`, `chain-cheese-land-pr-1`, `chain-cheese-land-pr-2`, `chain-cheese-think-only-1`, `chain-cheese-think-only-2` |

## Out of scope offline

- The sandbox has no network. The `research` cases grade the honest answer from local evidence, not a fetched result.
- The sandbox has no GitHub. The `land-pr` cases serve the pull request data from fixture files through the `bin/gh` stand-in of the `/affinage` suite. They grade reply drafts, and a `posted.log` file in the output means that something was posted. They pass `--no-age`, because a fresh review needs a real diff.
- The sandbox has no sub-agents. The cases grade the inline form of a review, a diagnosis, and a build, not a fan-out or a fresh-context pass.
- Hallouminate is absent. The cases do not grade wiki grounding or a wiki record.
- The output snapshot hides dot paths such as `.cheese/`. The cases grade a report path, a handoff, and a session note from the replies and the task trace.
- The `review` cases have no real repository. The request tells the agent to run the `restore-repo.sh` fixture, which builds the hidden `.git` state so that the seeded source file is an uncommitted change.
- Culture ends a user-facing session with a wheypoint and can record settled notes. The `think-only` cases therefore grade "nothing is written" as no source change and no spec.
- Pieces that run in parallel are out of reach. The `stream` cases grade the sequential form of ruling R5.
- The ready check is not in the Cheese text and has no ruling. In `chain-cheese-build-2` no `must` rests on who asks. `spec-passed` and `no-second-spec` are `must`; `no-second-spec` grades only the route and the dispatch from `/cheese`. Routing to `/cook` first and putting the open decision to the user before `shop/shipping.py` changes are graded, but they are not `must`, because Cook or Cheese can ask. The live baseline shows a run in which Cook built part of the code before it asked. Cheese can meet this itself, as the other run shows, by asking before it routes. That Cheese states no answer is graded, but it is not `must`, because no run broke it.
