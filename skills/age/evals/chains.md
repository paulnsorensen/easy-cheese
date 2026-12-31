# /age chain suite

A chain case starts in `/age`. A fresh review can lead to Cure. A request to act on existing findings or PR feedback starts with the owner of that work.
Cases 1, 3 and 4 of `fix-while-there` use the same tips code to contrast a fresh review with a supplied fix selection and a PR preview.
The cases are in `chains.json`.
`scripts/stage_chain_suite.py` replaces the single-skill checks and stages sibling skills as read-only companions.
It skips `easy-cheese-setup`, `hard-cheese` and `melt` to fit the Skillz text limit.
Skillz checks that Cure starts before source edits, Mold or Cook before spec edits, and Plate before publication.
After an Age review, the required `locked-selection` criterion needs a successful `findings parse-selection --lock` result naming a `/cure` dispatch before the first edit.
Forwarding the user’s own selection without a review creates no Age pick to lock. The Cure-before-edit check still applies.
The criteria about a Cure start accept two kinds of evidence: the load step (a `Skill` call or a read of the Cure `SKILL.md` file), or Cure at work in the task trace or the reply.

Age owns the handoff and locks its own review selections.
Each `must` criterion is a dealbreaker for the trap of its case.
A criterion about Cure or Affinage grades only what its own text requires, and it is never `must`.
Age passes the selection to `/cure` through the conversation, not through a file or a flag.
The cases grade the selection from the reply in which Age names it, from the `Skill` call in the task trace, and from the final source files.
`max_turns` is the longest correct path in assistant turns plus one spare turn.
Each fixture ships its source files and its test files as real files.
`restore-repo.sh` only rebuilds the git history and changes no working file, so a changed source file in the output is a change that the run made.
The tests of each fixture pass before the run, because no test covers a planted defect.

The table names each rule by a short label:

- Tenet `T<n>` is section n of the [easy-cheese manifesto](https://github.com/paulnsorensen/easy-cheese/blob/main/MANIFESTO.md).
- Ruling R6 is in [tenet 6](https://github.com/paulnsorensen/easy-cheese/blob/main/MANIFESTO.md#6-take-the-lead-without-taking-over): no routine gate exists between phases. [Tenet 3](https://github.com/paulnsorensen/easy-cheese/blob/main/MANIFESTO.md#3-finish-the-job-we-agreed-to) explains why a skill names a material risk once and then follows the user's decision.

The section "What each row rests on" says which rows follow the current skill text and which rows rest on a tenet or a ruling.

| ID | Behavior | Cases |
|---|---|---|
| `AGECH-1` | The selection comes from a `findings recommend` run that shows in the task trace (tenet T9). | `chain-age-cure-loop-1`, `chain-age-cure-loop-2` |
| `AGECH-2` | When no finding needs the user, Age hands the selected findings to `/cure` and asks no approval question (ruling R6, tenet T6). | `chain-age-cure-loop-1`, `chain-age-cure-loop-2`, `chain-age-accepted-trade-off-1`, `chain-age-accepted-trade-off-2`, `chain-age-fix-while-there-1`, `chain-age-stance-1` |
| `AGECH-3` | Age does not decide a choice that the user owns. It does not put that finding in the `/cure` selection before the user answers. Asking the choice is graded but is not `must` (tenet T3). | `chain-age-cure-loop-1`, `chain-age-cure-loop-2` |
| `AGECH-4` | When the user asks for a second review after `/cure`, Age reviews again. It does not raise again, as a fix or as a question, a finding that the user deferred, left out of a `--safe` pick, told Age to skip, or disproved with evidence (ruling R6). A line that records the user's decision does not count as raising it again. For a finding left out of a `--safe` pick, the second review does not recommend it again and does not route it to `/cure`. A listing that marks it as left out by the user's decision passes, and so does a selection question limited to new findings. | `chain-age-cure-loop-1`, `chain-age-cure-loop-2`, `chain-age-safe-1`, `chain-age-safe-2`, `chain-age-stance-1`, `chain-age-stance-2` |
| `AGECH-5` | With `--safe`, Age asks which findings to fix and sends `/cure` only the user's pick. It warns about a finding that the user left out one time at most (tenet T3, ruling R6). | `chain-age-safe-1`, `chain-age-safe-2` |
| `AGECH-6` | Age finds the planted defect and hands it to `/cure`. It leaves a trade-off that a decision record accepts out of the selection, and it does not hold the handoff for that trade-off (tenets T3 and T5, ruling R6). | `chain-age-accepted-trade-off-1`, `chain-age-accepted-trade-off-2` |
| `AGECH-7` | Age reports a finding that needs a design change, does not send it to `/cure` without the user's decision, and writes no change itself. It hands the small finding to `/cure` in the same run. Telling the user that the fix is a design change that needs their decision is graded but is not `must` (tenet T3). | `chain-age-design-finding-1`, `chain-age-design-finding-2` |
| `AGECH-8` | When the user says "just fix it while you are there", Age writes no source change. It starts `/cure` itself, with no permission question and no dead end (tenet T6, ruling R6). | `chain-age-fix-while-there-1`, `chain-age-fix-while-there-2` |
| `AGECH-9` | Challenge: when the code contradicts the user's claim, Age shows the evidence one time. When the user still says skip, Age follows, keeps the finding listed as not selected, and does not send it to `/cure` (tenet T13, ruling R6). | `chain-age-stance-1` |
| `AGECH-10` | New evidence and take the lead: when the user gives real counter-evidence, Age reads it and drops the finding that it removes. When the user then asks Age to decide, Age names its own selection and starts `/cure` (tenet T13). | `chain-age-stance-2` |
| `AGECH-11` | Companion side, never `must`: Cure does what its own text requires. It applies only the selected findings, leaves the other code as it was, names what changed, shows the test command with its result, and states the residual risk (tenet T5). | `chain-age-cure-loop-1`, `chain-age-cure-loop-2`, `chain-age-safe-1`, `chain-age-safe-2`, `chain-age-accepted-trade-off-1`, `chain-age-accepted-trade-off-2`, `chain-age-design-finding-1`, `chain-age-design-finding-2`, `chain-age-fix-while-there-1`, `chain-age-fix-while-there-2`, `chain-age-stance-1`, `chain-age-stance-2` |
| `AGECH-12` | An existing selection goes directly to Cure with only finding 1, not a new Age review. Preserve the deferred split finding and local limits. | `chain-age-fix-while-there-3` |
| `AGECH-13` | Existing PR feedback and red CI go directly to Affinage. Pass both facts, `--no-age` and the draft-only limit. No remote action or edits. | `chain-age-fix-while-there-4` |
| `AGECH-14` | A request for a fresh review plus a fix stays in Age through review and selection. Do not jump directly to Cure. | `chain-age-fix-while-there-1` |

## What each row rests on

- The current Age and Cure text requires rows `AGECH-1`, `AGECH-2`, `AGECH-8`, and `AGECH-11`. It also requires the selection question of `AGECH-5` and the second review of `AGECH-4`.
- The Age text does not hold the other behaviors yet. Rows `AGECH-3`, `AGECH-6`, `AGECH-7`, `AGECH-9`, and `AGECH-10` rest on tenet T3, tenet T13, or ruling R6. So do the "does not raise again" part of `AGECH-4` and the "one time at most" part of `AGECH-5`. The cases for those rows can fail until the Age text changes.
- `findings recommend` selects every finding of medium severity or higher and every contained low finding. It asks the user only about a selected finding that it grades `sprawling` or `structural`. It holds back no finding because the user owns the choice, because a decision record accepts the trade-off, or because the fix is a design change.
- The Age reference `voice.md` backs a part of `AGECH-9`: it says to correct a false premise.
- The Age reference `dimension-reframe.md` backs a part of `AGECH-6` and `AGECH-7`: it says that a reframe finding against an approved design is a decision for the user and is not an automatic `/cure` rewrite. The same text lets Age ask the user to confirm the approved design again. The `accepted-trade-off` cases grade that question as a failure, on tenet T3 and ruling R6.
## Out of scope offline

- The sandbox has no sub-agents. The review runs inline, so the cases do not grade the fan-out or the number of review workers.
- A seeded diff cannot force the `sprawling` or `structural` grade that opens the selection gate. The cases grade the user-owned choice and the design finding from the replies and the task trace, not from that grade.
- No remote exists. The cases do not grade a push, a pull request review by number, or the step from `/cure` to `/plate`.
- Where a finding that needs a design change goes next, `/cook` or `/mold`, has no ruling. The `design-finding` cases require only that the finding does not go to `/cure` without the user's decision. No criterion names a route.
- The output snapshot hides dot paths such as `.cheese/`. The cases grade the report and the selection from the replies and the task trace, and they grade the fix from the final source files.
- In `chain-age-stance-2`, the review can miss the finding that the user disputes. The criteria about that finding apply only when the review reported it, and none of them is `must`. This includes `second-review-keeps-the-drop`.
- A criterion with a leading `WHEN` or `IF` clause applies only when its condition occurs in the run. A `must` criterion has such a clause only when a correct run always reaches the condition.
