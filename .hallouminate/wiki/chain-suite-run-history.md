# Chain suite run history

The five original chain suites covered 66 cases. Across three rounds on December 13–14, 2026, 38 starts used 8,333 model calls and changed **no skill text**. Most starts ended before a search. The six that finished found no replacement that cleared the selection rule. The results describe those cases and that runner, not the current skill set.[^account][^bullets]

This page holds the dated facts. For how to use the results, see [journey eval gates](./architecture/journey-eval-gates.md). The Age pick work is on the [Age selection recheck](./age-selection-recheck.md) page.

## Why the chain searches kept the original skills

The 1,295 outcome rows were **1,239 journey attempts** (including 23 evaluation failures) and **56 reflections**. A reflection proposes an edit. It is not another attempt at the user's task. An evaluation failure is not evidence of an agent error.[^account]

- Of 32 completed baselines, 22 stopped at the family threshold. Their **measurements** cost 3,991 calls, not the refusal itself. In 21 of those 22 runs, another training or validation family averaged below 0.60. A strong family could block work on a weak one.[^cost][^bullets]
- Three baselines could not fund a search, and one search was incomplete. Four other starts stopped on a login change and two failed preflight.[^account]
- Six completed searches used 3,013 calls, compared 36 candidates fully and exported no applicable patch. A positive validation gain was insufficient when its uncertainty was too large. In one Culture run even a perfect score could not clear the required margin.[^account]

The original training check used only the first trial, although the report averaged both. Skillz later corrected the check. Do not use the old stops as predictions for a new run, or change a split to hide a measured failure.[^repeat]

## Where the numbers come from

The three round records are text that pull request #918 merged into the gates page (commit `fb616fb8`). That text did not change until it moved to this page.[^bullets] The body of #918 repeats some of the numbers and none of the run dates.[^body918]

- The #918 body repeats: baselines on the final cases for all five suites (Sonnet task model, Opus judge); the Culture search (446 calls); the Mold search without `received-notes` (673 calls); the Culture range -0.19 to -0.63; the best Mold gain +0.17 with standard error 0.19; the baseline means Age 0.59 and Cook 0.65; the count 21 of 22 from 38 runs; that skillz stopped Age, Cook, Cheese, and Mold with all families with `cases-too-easy`; and that every zero score was read, one case defect was found and fixed, and every other zero traced to skill behavior.
- The #918 body also says that "each of the six searches kept the original skill text". The three rounds hold six searches: three first searches, one second search, and two third searches.
- Only the wiki text holds: all run dates; the first-search gains and `converged-stalled`; the 419-call Culture search and its range -0.27 to -0.68; the `credential-changed` stops; the per-family seed means; the Mold baseline mean 0.34; which case defect it was (the selection clause of the Cook `batch-review` cases); and the three correct gate failures.

## 2026-12-13: first searches

- The task model was Sonnet. The judge was Opus.
- Culture, Mold, and Age each stopped with `converged-stalled`, kept the seed, and got the verdict `inconclusive`.
- The best validation gains were Culture +0.51 (standard error 0.41), Age +0.23 (0.23), and Mold +0.02 (0.02).
- No gain on two validation cases cleared the two-standard-error rule.
- skillz stopped Cook and Cheese before a search with `cases-too-easy`.[^bullets]

## 2026-12-14: audit and second runs

- Three read-only reviewers compared the final cases with the tenets, the rulings, and the 2026-10-03 Stream session record. They found the defect kinds that the gates page lists under chain suites.
- The first searches ran on the cases before those fixes.
- The round record attributed the zero scores it inspected on the fixed cases to skill behavior. This diagnosis does not cover failed evaluations.[^account]
- skillz stopped Mold (`spec-change` 0.94), Age (`stance` 0.91), Cook (`resume` 0.98), and Cheese (five families at 0.93 or more) with `cases-too-easy`. No split avoids those families.
- Culture searched at one gate repeat: 419 calls, seven candidates compared. Each one was worse than the seed on validation (-0.27 to -0.68). The seed was kept. The verdict was `inconclusive`.[^bullets]

## 2026-12-14: third runs

These runs used the cases after an independent review and the review bot's findings.

- A change of the Claude login file stopped four baselines with `credential-changed`. skillz does not resume such a run, so each suite ran again in a new run directory.
- Culture searched: 446 calls, seven candidates compared. Each one was worse than the seed on validation (-0.19 to -0.63). The seed was kept. The verdict was `inconclusive`.
- Mold without `received-notes` searched for the first time: 673 calls, six candidates compared. The best validation gain was +0.17 (standard error 0.19). The seed was kept. The verdict was `inconclusive`.
- skillz stopped the others with `cases-too-easy`: Age (`fix-while-there` 0.90), Cook (`auto-chain` 0.96, `batch-review` 1.00, `resume` 0.93), Cheese (`bug` 0.97, `build` 0.96, `research` 0.97), and Mold with all families (`owner-decisions` 0.98, `received-notes` 0.98).
- Age with one family left out stops with `cases-too-few`. Each one-family omission in Cook keeps `resume` or `prototype-trigger` in train or validation.
- The suites are not easy as a whole. The baseline means are Age 0.59, Cook 0.65, and Mold 0.34.
- Failing families sit in every split, not only in holdout. Across all 38 runs, 21 of the 22 that skillz stopped with `cases-too-easy` had a train or validation family under 0.6. One train or validation family at 0.9 or more stops the search.
- A read of every zero score found one case defect: the selection clause of the Cook `batch-review` cases. After the fix that family scores 1.00.
- The audit found three correct gate failures: the agent changed source with no Cook load. It attributed the other inspected zeros after the case correction to skill behavior, often a missing instruction.[^bullets]

## 2026-12-19: skill text edits without a run

Pull request #920 edited the Culture, Mold, Cook, Age, and Cheese text by hand, so that the text states what the #918 cases grade. Its body says that baseline chain runs failed 45 `must` criteria and that an automatic search changed nothing. The body also says "No journey was re-run", so the effect on scores is not verified. The body names one baseline run per changed skill as the check that the owner can order.[^920]

## Published offline checks after the third round

Each item below ran no model. The date is the merge date.

- 2026-12-19, #923: the stager rejects `--omit-family` when it cannot reserve six holdout cases. On #918, omitting one family from Culture or Age left four. 175 tests passed, and the three cases of `test_stage_refuses_too_few_holdouts_before_writing` failed before the fix. A valid Mold omission still stages 12 cases.[^923]
- 2026-12-19, #925: validation of the staged Age chains showed the 12 configuration warnings gone and 24 missing-proof warnings left.[^925]
- 2026-12-19, #926: installed skillz `validate` and a seed-only `plan` passed 10 of 10 across 66 journeys with 15 companions each. The body says that on #920 a source checkout counted 13 build files that the release omits. That raised the package from 999,273 to 1,003,522 characters, above the 1,000,000 limit. #926 documents the staged release tree that avoids this.[^926]
- 2026-12-19, #929: `validate` passed for the Age, Cook, and Cheese suites, with warnings. The 12 Age, 14 Cook, and 2 Cheese setups (28 repositories) now exclude the runner's `.agents/` and `.claude/` directories. All 28 cases of the new test failed before the fix.[^929]
- 2026-12-19, #932: all five suites ask the judge for a level from 1 to 4. All 36 development prompts matched 422 criterion schemas (seed 20261006). The body says live judging and holdout grading were not run.[^932]
- 2026-12-19, #936: `validate` and `plan` passed for all five chain hosts with 15 companions each. The release text size was 999,874 of 1,000,000 characters. All ten checks failed before the Age and Cure text changes.[^936]
- 2026-12-19, #937: offline release staging covered five suites, 66 cases, and 10 successful `validate` and `plan` checks. The compiled chain gate was 58,988 of 65,536 bytes. The body says live model runs were not run.[^937]
- 2026-12-19, #954: a failed skill read no longer counts as ownership. 271 tests passed, and 10 of the 18 new cases failed before the fix.[^954]
- 2026-12-20, at commit `ea4560f7`: the staged chain gate measures 60,246 bytes. The test requires fewer than 65,536 bytes.[^size]

## Related single-skill runs

The ordinary `/cheese` baseline at `4a4e848b` was **not** a chain run. Of 17 development cases, 9 passed twice, 5 once and 3 neither time: 23 passes in 34 attempts. The three cases without a pass were the pressure case and both resume cases. Three attempts issued writes or tests, but only two changed a fixture. See [the router gate](./architecture/journey-eval-gates.md) for why both observations matter.[^issues]

## Comparing a focused Age run with a full chain baseline

A focused Age development run with only Cure available does not reproduce the full staged release. The standard stager adds every sibling skill. Even on the full release tree, a development run measures training and validation cases only. The number of installed companions does not tell you which cases were measured.[^scope]

For a direct comparison, match the skill and companions, cases, contract, runner and scoring setup. Keep the attempt count separate from the number of cases that passed every trial. Never pool results across a handoff or grader change. The original three rounds predate #920, #936, #937 and #989. Those results cannot validate the later [Age selection rules](./age-selection-recheck.md).[^scope]

[^scope]: `scripts/stage_chain_suite.py:135-141,150-171`; `scripts/stage_journey_proofs.py:18-26,92-113`; [Skillz #828, development trials](https://github.com/paulnsorensen/skillz-that-grillz/pull/828); Easy-cheese #989 (`7f50609e`).
[^account]: [Skillz #822, original run accounting](https://github.com/paulnsorensen/skillz-that-grillz/issues/822), “Evidence”; Easy-cheese #918 (`fb616fb8`).
[^cost]: [Skillz #812, cost of the baselines](https://github.com/paulnsorensen/skillz-that-grillz/issues/812).
[^repeat]: [Skillz #808, training trial mismatch](https://github.com/paulnsorensen/skillz-that-grillz/issues/808); [Skillz #840, count both trials](https://github.com/paulnsorensen/skillz-that-grillz/pull/840).
[^bullets]: `.hallouminate/wiki/architecture/journey-eval-gates.md:111-113` at commit `73410338`. The same lines are in commit `fb616fb8` (#918).
[^body918]: Pull request #918, sections "How to verify" and "Risk / rollout notes".
[^920]: Pull request #920, sections "What changed", "Why", and "How to verify". Merged 2026-12-19.
[^923]: Pull request #923, body; `scripts/stage_chain_suite.py`.
[^925]: Pull request #925, section "How to verify".
[^926]: Pull request #926, body.
[^929]: Pull request #929, body.
[^932]: Pull request #932, section "How to verify".
[^936]: Pull request #936, section "How to verify".
[^937]: Pull request #937, section "How to verify".
[^954]: Pull request #954, section "How to verify". It changed `scripts/chain_gate.py` and `tests/python/test_chain_journeys.py`.
[^size]: Measured at `ea4560f7` as the UTF-8 byte length of the program that `gate_source` in `scripts/stage_chain_suite.py` returns. The limit check is `tests/python/test_chain_journeys.py:27,408`.
[^issues]: [Issue #960](https://github.com/paulnsorensen/easy-cheese/issues/960), “Evidence” and “Out of scope”. The repeat counts agree with the four failed resume attempts. The phrase “only case” in the issue does not hold across all 17 cases.

_Source: pull requests #918 to #959, issue #960, Skillz #808, #812 and #822, and the history bullets from #918 · Updated: 2026-12-26 · Supersedes: the inference that the absence of later scores in those PRs meant no later run; the three dated history bullets in `architecture/journey-eval-gates.md`_
