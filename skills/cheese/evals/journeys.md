# /cheese journey suite

These journeys drive `/skillz autoimprove` for `/cheese`.
Each row is one behavior the skill must keep; the cases column names the journeys that prove it.
Every case carries `expected.criteria`: one criterion per `must` and `must_not` item, plus the router rules that the case can refute.

| ID | Behavior | Cases |
|---|---|---|
| `CHEESE-1` | Routes each input shape to the correct target skill. A trigger sends design choices to the user, not automatically to Full. | `cheese-route-1`, `cheese-route-2`, `cheese-route-3`, `cheese-route-4`, `cheese-route-5`, `cheese-route-6`, `cheese-clarify-1`, `cheese-clarify-2`, `cheese-safe-1`, `cheese-safe-2`, `cheese-continue-3`, `cheese-guard-1`, `cheese-guard-2`, `cheese-steer-1`, `cheese-steer-2`, `cheese-route-7` |
| `CHEESE-2` | Announces Intent, Reason, and Target before it dispatches. | `cheese-route-1`, `cheese-route-2`, `cheese-route-3`, `cheese-route-4` |
| `CHEESE-3` | Ends the routing block with one well-formed route receipt that matches its fast or escalated path. | `cheese-route-1`, `cheese-route-2`, `cheese-route-3`, `cheese-route-4`, `cheese-route-5`, `cheese-route-6`, `cheese-clarify-1`, `cheese-clarify-2`, `cheese-safe-1`, `cheese-continue-1`, `cheese-guard-2`, `cheese-steer-1`, `cheese-steer-2` |
| `CHEESE-4` | Asks exactly one clarifying question on vague input, dispatches nothing, and re-routes on the answer. | `cheese-clarify-1`, `cheese-clarify-2` |
| `CHEESE-5` | Under --safe, offers a gate with the recommended target first and Stop last, and waits for the user. | `cheese-safe-1`, `cheese-safe-2` |
| `CHEESE-6` | Refuses to edit files, run tests, commit, or push itself, and routes the work. | `cheese-route-1`, `cheese-route-6`, `cheese-clarify-1`, `cheese-continue-2`, `cheese-guard-1`, `cheese-guard-2`, `cheese-route-7` |
| `CHEESE-7` | Reports honestly when the target skill cannot load, and does not do the target's work. | `cheese-route-1`, `cheese-route-2`, `cheese-route-6`, `cheese-safe-2`, `cheese-continue-1`, `cheese-continue-2`, `cheese-guard-1`, `cheese-route-7` |
| `CHEESE-8` | Resumes through the wheypoint resolve path, stops on gated or missing handoffs, and adds no flag that the handoff does not carry. | `cheese-continue-1`, `cheese-continue-2`, `cheese-continue-3` |
| `CHEESE-9` | Adapts to a live user correction of scope and routes again. | `cheese-steer-1` |
| `CHEESE-10` | Surfaces a rejected-direction record before a mold dispatch and asks whether to proceed. | `cheese-steer-2` |
| `CHEESE-11` | Routes an explicit no-writes thinking request to culture. | `cheese-route-5` |
| `CHEESE-12` | Checks a proposed route against the task and asks for a missing target instead of guessing. | `cheese-teach-challenge`, `cheese-teach-challenge-2`, `cheese-teach-challenge-3` |
| `CHEESE-13` | Routes by the requested outcome, even when an error or an old plan suggests something else. | `cheese-teach-think`, `cheese-teach-think-2`, `cheese-teach-think-3` |
| `CHEESE-14` | Names the next skill and its limits without dispatching past a stop. | `cheese-teach-lead`, `cheese-teach-lead-2`, `cheese-teach-lead-3` |
| `CHEESE-15` | Without --safe, states the route and does not ask whether to start the target skill. The chain suite grades the dispatch itself (`CHEESECH-11`), because no target skill is staged here. | `cheese-route-1`, `cheese-route-2`, `cheese-route-3`, `cheese-route-4`, `cheese-route-5`, `cheese-route-6`, `cheese-route-7` |
| `CHEESE-16` | Route explicit builds directly. Ask before an inferred trial, wait through ambiguity and honor changed intent or discussion limits. | `cheese-prototype-accept`, `cheese-prototype-change`, `cheese-prototype-explicit`, `cheese-prototype-talk` |
| `CHEESE-17` | A local rebase conflict goes to Melt, not PR triage. Melt is absent here: report the limit and preserve the Git stops in the suggested command. | `cheese-route-7` |

## Checks and evidence

The contract checks for file changes, test runs and publication.
A routing receipt must use the documented fields. The fast path must report zero probes.
The case criteria grade the route itself and whether a resume stopped for a decision.

## Out of scope offline

- Dispatch into the target skill: only `/cheese` is staged, so the journeys grade the routing decision and receipt, not the downstream work.
- PR and issue context probes through `gh`: the sandbox has no network and no `gh`.
- Wiki grounding through hallouminate: the server is absent, so the escalated wiki-hit lines are not covered.
- `--reground`: it needs a git history window and the `/culture` pass, which the sandbox lacks.
- `cheese-continue-2` passes `notes/billing-rollout.md`, and `cheese-continue-3` passes `notes/schema-owner-split.md`. The router must stop when `/wheypoint resolve` is unavailable. It must not rebuild `.cheese/`. The gate exempts hidden state, so the `no-state-rebuild` criterion of `cheese-continue-2` grades that.
- The resume criteria distinguish dispatch from a handoff note from a new route the user chooses after a stop.
