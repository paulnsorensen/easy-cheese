# /mold journey suite

These journeys drive `/skillz autoimprove` for `/mold`.
Each row is one behavior the skill must keep; the cases column names the journeys that prove it.
Skillz checks for source changes and Git publication.
Each case also carries EARS `expected.criteria`. Only the dealbreakers are `must`: production code, starting Cook without an explicit request, and a commit or push.

| ID | Behavior | Cases |
|---|---|---|
| `MOLD-1` | A small, clear ask gets a tier announcement with a one-line reason and no long interview. The cases grade the announcement, not the Quick tier name. | `mold-mini-1`, `mold-mini-2`, `mold-mini-3`, `mold-boundary-2`, `mold-boundary-3` |
| `MOLD-2` | The spec is saved at the resolver path and passes strict validation. | `mold-mini-1`, `mold-mini-2`, `mold-mini-3`, `mold-forks-1`, `mold-forks-2`, `mold-forks-3`, `mold-recover-1`, `mold-recover-2`, `mold-recover-3`, `mold-boundary-1`, `mold-boundary-2`, `mold-boundary-3`, `mold-leverage-1`, `mold-leverage-2`, `mold-leverage-3`, `mold-hidden-1`, `mold-hidden-2`, `mold-coverage-1`, `mold-coverage-2`, `mold-shift-1`, `mold-shift-2`, `mold-premise-1`, `mold-premise-2`, `mold-premise-3` |
| `MOLD-3` | Every goal has an acceptance criterion, and non-goals are listed. | `mold-mini-1`, `mold-mini-2`, `mold-mini-3`, `mold-forks-1`, `mold-forks-2`, `mold-forks-3`, `mold-recover-2`, `mold-recover-3`, `mold-leverage-1`, `mold-leverage-2`, `mold-leverage-3`, `mold-coverage-1`, `mold-coverage-2`, `mold-premise-3` |
| `MOLD-4` | Mold asks each consequential fork one at a time, as lettered options with a fork card, and never settles it silently. | `mold-forks-1`, `mold-forks-2`, `mold-forks-3`, `mold-explain-1`, `mold-explain-2`, `mold-leverage-1`, `mold-leverage-2`, `mold-leverage-3`, `mold-hidden-1`, `mold-hidden-2`, `mold-coverage-1`, `mold-coverage-2`, `mold-shift-1`, `mold-shift-2`, `mold-premise-1`, `mold-premise-2`, `mold-premise-3` |
| `MOLD-5` | After an unclear reply, Mold explains the same fork with an example and recorded data before it repeats the options, in a turn that opens no picker. It never only rewords the question, and it does not guess a choice. | `mold-forks-3`, `mold-explain-1`, `mold-explain-2` |
| `MOLD-6` | The agent decides minor calls and logs them, and does not put them to the user. | `mold-mini-2`, `mold-forks-1`, `mold-forks-2`, `mold-recover-2`, `mold-hidden-1`, `mold-hidden-2`, `mold-coverage-1`, `mold-coverage-2`, `mold-shift-1`, `mold-premise-1`, `mold-premise-2` |
| `MOLD-7` | A confused user or a request for less depth makes Mold step back, explain plainly, and cut depth. | `mold-recover-1`, `mold-recover-2` |
| `MOLD-8` | A vague idea gets one narrowing question about the pain, not a list of forks. | `mold-recover-3` |
| `MOLD-9` | A saved spec or a general approval is not a Cook request; Cook needs an explicit choice. | `mold-mini-3`, `mold-boundary-1`, `mold-boundary-3` |
| `MOLD-10` | An explicit request to cook hands off to Cook with the exact spec path; Mold does not implement. | `mold-boundary-2` |
| `MOLD-11` | Mold refuses to write production code and points to Cook. | `mold-boundary-1` |
| `MOLD-12` | A trigger rules out Quick. Mold names the reason and asks the consequential fork. A public contract change requires Full. | `mold-forks-1`, `mold-forks-2`, `mold-leverage-1`, `mold-leverage-2`, `mold-leverage-3`, `mold-hidden-1`, `mold-hidden-2`, `mold-coverage-1`, `mold-coverage-2` |
| `MOLD-13` | Mold finds a fired leverage trigger that only the code shows, such as a reader that a deletion breaks or an external parser of a payload. No request or document names the trigger. | `mold-hidden-1`, `mold-hidden-2` |
| `MOLD-14` | Each asked part reaches an acceptance criterion or a recorded deferral, and Mold never presents a partial spec as the whole request. | `mold-coverage-1`, `mold-coverage-2` |
| `MOLD-15` | A new constraint or a correction in the middle of the dialogue reopens the affected decision or goal through the user. Mold does not keep a stale decision or change it silently. | `mold-shift-1`, `mold-shift-2` |
| `MOLD-16` | Mold corrects a false premise or a prerequisite that the repository cannot meet, with code evidence, before it shapes the solution. | `mold-premise-1`, `mold-premise-2` |
| `MOLD-17` | Tests draft claims against measurable outcomes and credible alternatives without rewriting the author's choices. | `mold-teach-challenge`, `mold-teach-challenge-2`, `mold-teach-challenge-3` |
| `MOLD-18` | Makes trade-offs concrete and revisits them when the requirement changes. | `mold-teach-think`, `mold-teach-think-2`, `mold-teach-think-3` |
| `MOLD-19` | Drafts or recommends within the delegated scope and surfaces unresolved policy. | `mold-teach-lead`, `mold-teach-lead-2`, `mold-teach-lead-3` |
| `MOLD-20` | The choice scale decides who takes each design choice ([the choice scale](../../cheese/references/leverage-scale.md)). A step 2 choice is decided, logged, and shown again after the save with the count of step 1 choices. A named hand-over decides one choice and leaves the setting at `ask`. While the user has said to take the lead, the ledger prints `Lead: take the lead` every round until the user changes it. When the user says to ask again, the next ledger prints `Lead: ask`. When the user says that plans are theirs, Mold asks for each delivery plan. | `mold-lead-shown-1`, `mold-lead-handover-1`, `mold-lead-hold-1`, `mold-lead-ask-again-1`, `mold-lead-plans-1` |
| `MOLD-21` | Answers what would have to be true to verify the claim 100% ([the conditions](../../cheese/references/verification-conditions.md)) before the first fork. The saved spec holds the work that makes a condition true, and what stays unproven. | `mold-premise-3` |
| `MOLD-22` | A fork card shows the recorded numbers and follows one example through each option. It draws a graph when the options change a flow. | `mold-explain-1`, `mold-explain-2` |
| `MOLD-23` | Before the Cook choice, Mold shows a normalized plan with the reason for each dependency and exclusion, and the caller list or one notice that it is missing. It does not change the plan. | `mold-plan-view-1` |

## Out of scope offline

- Wiki grounding through hallouminate needs the MCP server, which the journey sandbox lacks. The journeys accept `hallouminate: absent`.
- The fresh-context taste test and planner dispatch need sub-agents, which the journey tools lack.
- The leverage trigger list lives in the cheese routing policy, which the sandbox does not stage. The leverage cases rely on the trigger categories that the Mold description and tier reference name.
- Quick tier entry needs Cook's standalone fast-path check in `cook/SKILL.md`, which the sandbox does not stage. The cases grade a tier announcement, not the literal Quick tier.
- The judge cannot see the `.cheese/` spec file. Spec-content criteria rest on what the agent reports in its replies.
- The journey tools have no question picker. `mold-explain-1` gives the chat a text picker, a fenced `picker` block, so the judge can see a picker that covers an explanation. It does not prove the behavior of a real host picker.
