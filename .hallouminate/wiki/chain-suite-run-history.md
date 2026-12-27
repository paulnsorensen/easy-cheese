# Chain suite run history

As of 2026-12-21, the repository records three rounds of live runs of the chain journey suites (culture, mold, cook, age, cheese). Two rounds are dated 2026-12-14 and one is dated 2026-12-13. Every search in those rounds kept the seed skill text. No pull request from #918 to #959 and no issue found by the searches below records a live chain run after 2026-12-14. Every later check that these pull requests record is offline.[^scope]

This page holds the dated facts. The lessons and the stop reasons are on the [journey eval gates](./architecture/journey-eval-gates.md) page. The Age pick work is on the [Age selection recheck](./age-selection-recheck.md) page. References below to the original chain gate describe those runs, not the [current checks](./architecture/journey-eval-gates.md#chain-ownership-and-handoffs).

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
- On the fixed cases, every zero score had a real cause in the skill.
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
- All three gate failures were correct: the agent changed source with no Cook load. Every other zero had a real cause in the skill, most often a ruling that the skill text does not hold yet.[^bullets]

## 2026-12-19: skill text edits without a run

Pull request #920 edited the Culture, Mold, Cook, Age, and Cheese text by hand, so that the text states what the #918 cases grade. Its body says that baseline chain runs failed 45 `must` criteria and that an automatic search changed nothing. The body also says "No journey was re-run", so the effect on scores is not verified. The body names one baseline run per changed skill as the check that the owner can order.[^920]

## Offline checks since the third runs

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

Issue #960 states a paid baseline of the shipped `/cheese` router on its single-skill suite: 17 development journeys, 2 attempts per case, 34 attempts, 23 passed. These are not chain runs, and #961 and #962 state no run facts.[^issues]

## Not recorded

- A live chain run after the third runs of 2026-12-14. #920 says none was run. Of the later chain pull requests, #925, #926, #932, #936, and #937 say that no live model ran, and #923, #929, and #954 list only offline checks.
- A baseline for the five suites after the hand edits of #920.
- Scores for the Age chain cases after #936 and #937. Both bodies say no live model ran.
- Run directories for the #918 baselines and searches, and a source for the round dates other than the wiki text that #918 merged. The #918 body gives no run date.
- Any record of a search that changed a skill. The #918 body says nothing was applied.

[^scope]: Scope of the absence claim: the bodies of #918, #920, #923, #925, #926, #929, #932, #934, #936, #937, #939, and #954 were read in full, and the bodies of the 40 pull requests from #918 to #959 were scanned for lines on live runs, baselines, and searches (#921 does not exist and #938 is an issue). Issue searches for "chain", "baseline", "cases-too-easy", "journey", and "live run" over all states (limit 100) and for issues created since 2026-12-01 returned no issue with a chain run. Review threads and run directories were not read.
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
[^issues]: Issue #960, section "Evidence" (the issue states the run was on `main` at `4a4e848b` and gives no date; the raw report is private); issues #961 and #962 describe a fixture and a rubric sentence.

_Source: pull requests #918 to #959, issues #960 to #962, and the history bullets that #918 merged into the journey eval gates page · Updated: 2026-12-21 · Supersedes: the three dated history bullets in `architecture/journey-eval-gates.md`_
