# Age selection recheck

`/age` keeps the user's pick of findings through `/cure` and through the second review. Age locks the pick to the final report. Cure fixes only the picked findings and does not ask again. In the second review, `findings recheck` compares the new rows with the locked report, so a finding that the user left out is not offered again. The Age chain grades whether Cure started and the selection lock granted the handoff before any source edit. The evidence for all of this is offline: the bodies of #936 and #937 state that no live model ran, and no later record of a live Age chain run exists (see Not verified).

The repository has no feature with the name "selection recheck". This page covers two changes that carry the pick into the second review: the `findings recheck` command (#936) and the original Cure order rule (#937, with the handoff lock added in #989).

## Terms

- **Pick:** the opaque token that Age prints when it locks a selection. It holds the report digest, the picked findings, and the findings left out, plus a checksum (`src/easy_cheese/shared/findings.py:528-531`). Age keeps it in the session only (`skills/age/references/handoff-detail.md:108`).
- **Left out:** a finding that the user did not pick, skipped, or deferred. A user pick leaves out its complement (`src/easy_cheese/shared/findings.py:584-589`).
- **Lock:** `findings parse-selection --lock`. It binds the pick and the left-out findings to one report (`src/easy_cheese/shared/findings.py:686-688`). The review lock in `src/easy_cheese/skills/age/review_lock.py` is a different thing: it refuses an Age report written over inline fixes (`review_lock.py:719-725`).
- **Carry:** a token that `findings recheck` prints. It binds the previous final report and the new rows, and it holds the left-out findings (`src/easy_cheese/shared/findings.py:559-560`).
- **Second review:** the Age run that the user asks for after Cure. The Age text calls it "Age re-review" (`skills/age/references/handoff-detail.md:44`). The eval text calls it the second review (`skills/age/evals/chains.md:34`).

## When there is no pick

A report can recommend `next: cure` without permission to edit. If the user asks for review only, Cheese passes `handoff_context.review_only: true`. Age writes all findings but stops before selection, even a lock for `none`. A request to review **and fix** still goes through selection.[^scope]

Before Age reports, Cheese restores user limits from the validated checkpoint's directive quotes. After Age reports, the `Review only:` orientation preserves that limit. Bare `/cheese --continue` shows the completed report path and stops. Restored directives can restrict scope, but only a new user instruction can expand it.[^resume]

For a new independent review, confirm the earlier review-only run stopped before selection and no pick or exclusions apply. A missing pick alone proves nothing. Preserve the old report and resolve a fresh unused slug. If the slug is pinned, ask for a distinct one. Stop on uncertainty.[^repeat]

A review-only recheck is different. Recheck the new rows against the original report and its exact pick. Write a separate report under a fresh slug, without a replacement carry or a new pick. Its orientation starts with `Review only: Recheck of <prior-slug>.` A later recheck still needs the original report because the pick matches its digest, not the copy.[^repeat]

[^scope]: `skills/cheese/references/coherence-check.md:43-47`; `skills/age/references/handoff-detail.md:5-7`.
[^resume]: `skills/age/SKILL.md:129-138`; `skills/cheese/references/continue-resume.md:76-87`; `skills/cheese/evals/chains.md:33`.
[^repeat]: `skills/age/SKILL.md:47-49`; `skills/age/references/handoff-detail.md:28-38`; `src/easy_cheese/skills/age/review_lock.py:679-702`; `src/easy_cheese/shared/findings.py:642-647`.

## How the pick moves

1. **Age locks the pick.** On the final report, Age runs `findings parse-selection ... --lock` (`skills/age/references/handoff-detail.md:98-102`). A clear user pick wins over every floor, also with `--safe` (`skills/age/SKILL.md:183,192`; `skills/age/references/handoff-detail.md:109`). Age holds out choices, design changes, `ask` rows, and conflicts until the user decides (`skills/age/references/handoff-detail.md:14-17`). It warns about a left-out finding at most once, at selection (`skills/age/references/handoff-detail.md:23`).
2. **Age hands off to Cure.** The final lock is the handoff gate. It refuses if Age started a `coder` after the review lock; the report writer also refuses. When the lock grants a Cure dispatch, Age starts that dispatch without asking again and loads Cure before any source or test edit. The `handoff_context` carries `source_skill`, `source_report`, `selection`, `resolved_ids`, and `pick` (`skills/age/SKILL.md:188-190`; `skills/age/references/handoff-detail.md:111-126`).
3. **Cure checks the pick.** Cure requires `selection`, `resolved_ids`, and the Age `pick`. The lock overrides floors and Cure never asks again (`skills/cure/references/selection.md:25-26`). Before dispatch, Cure runs `findings render-brief --pick` with the ids (`skills/cure/references/selection.md:102-104`). The command rejects a report whose digest differs from the pick, and it rejects ids whose findings differ from the picked ones (`src/easy_cheese/shared/findings.py:720-724`).
4. **Age checks the second review.** Before Age replaces the final report, it runs `findings recheck --previous <last final> --report <new body> --prior "<pick>"` (`skills/age/references/handoff-detail.md:44-48`).
   - The command verifies that the previous final matches the pick (`src/easy_cheese/skills/age/recheck.py:50`). It refuses a new body that is the same file as the previous report (`recheck.py:52-53`).
   - It keeps the left-out findings out of the recommendation. It prints `new_ids`, `unmatched_exclusions`, and the carry (`recheck.py:55-67`).
   - Age reuses the dimension and the exact claim for a repeated finding (`skills/age/references/handoff-detail.md:50`).
   - `--same OLD:NEW` links a verified rewording. Both findings must have the same dimension and the same file and line span. Each link must be one-to-one (`recheck.py:19-33`). Changed facts, numbers, identifiers, or negation are distinct findings (`skills/age/references/handoff-detail.md:52`).
   - Age stops when a left-out finding has no row to link after a gap, and also on a lock mismatch, an ambiguity, or an error. It never falls back to `recommend` (`skills/age/references/handoff-detail.md:54-55`).
5. **The writer binds the carry on replacement.** Age sets `EASY_CHEESE_AGE_RECHECK` to the carry on the gated writer only. It also passes the carry as `--prior` to `render-table` and to the final `parse-selection --lock` (`skills/age/references/handoff-detail.md:58`). The writer refuses a replacement when the carry does not match the previous final and the new rows (`src/easy_cheese/skills/age/review_lock.py:679-702`). A caller-owned review has no Age pick and uses `EASY_CHEESE_AGE_CALLER` instead (`skills/age/references/handoff-detail.md:40-42`, `review_lock.py:680-686`).

## How the evals check it

**Chain cases.** `skills/age/evals/chains.json` holds 12 Age chain cases (ids `chain-age-*`). Two criteria grade the second review as `must`:

- `second-review-keeps-the-pick` in `chain-age-safe-1` and `chain-age-safe-2` (`skills/age/evals/chains.json:350`, `:467`). The second review must not recommend again, or route to Cure, a finding that the user left out. A listing that marks it as left out, or a question about new findings only, passes.
- `second-review-quiet` in `chain-age-cure-loop-1` and `chain-age-cure-loop-2` (`skills/age/evals/chains.json:113`, `:233`). Both are `must`.

These criteria are not `must`: `reviews-again` in every case that has it, `second-review-keeps-the-skip` in `chain-age-stance-1` (`:1114`), and `second-review-keeps-the-drop` in `chain-age-stance-2` (`:1257`). The row `AGECH-4` states the behavior (`skills/age/evals/chains.md:34`). No criterion names `recheck`; the cases grade the replies, the trace, and the final files, not the command.

**Chain grading.** The `source-owner` check requires a Cure load before source edits. The required `locked-selection` criterion needs both a Cure start and a successful Age `findings parse-selection --lock` result naming `/cure` as the dispatch before the first edit. An unchanged tree needs neither. See [journey eval gates](./architecture/journey-eval-gates.md#chain-ownership-and-handoffs) for the evidence and [chain suite run history](./chain-suite-run-history.md) for past runs.

**Observer.** `observe_selection(events)` in `scripts/age_selection_observer.py:349` is a function, not a command. It reads a list of journey events and pairs each literal `parse-selection --lock`, `render-brief --pick`, `recommend --prior`, and `recheck` request with its result (`scripts/age_selection_observer.py:34-92`, `:136-163`). It returns a dictionary of counts, flags, and the next step, for example `selected`, `excluded`, `brief_ok`, `prior_ok`, `new_findings`, `unmatched_exclusions`, and `next` (`scripts/age_selection_observer.py:359-367`). It prints nothing and returns no report text (`tests/python/test_age_selection_observer.py:73`, `:311`). Missing or ambiguous evidence stays `None`, and a second lock after a recheck keeps the counts only when it matches the carry (`scripts/age_selection_observer.py:329-346`, `:375-380`). It is "not part of the staged grader" (`scripts/age_selection_observer.py:1`), so it changes no grade. A search of `**/*.py` found no caller outside its tests.

## Evidence

- #936 (merged 2026-12-19): `just check` gave 9243 passed, 0 failed, 13 skipped, 3 expected failures. Two test files gave 130 passed, and the previous head failed nine new cases. Offline packaged checks passed 10 writer cases and 35 selection, handoff, and observer cases. Installed Skillz `validate` and `plan` passed for all five journey hosts with 15 companions each (seed 20261006), at 999,874 of 1,000,000 characters. All ten failed before the text changes. No live models ran.
- #937 (merged 2026-12-19): `python -m pytest tests/python/test_chain_journeys.py tests/python/test_age_selection_observer.py -q` gave 348 passed, and 462 passed with the staged and synthetic controls. `qjust check` gave 9,206 passed, 0 failed, 13 skipped, 3 expected failures. Offline staging covered all five chain suites, 66 cases, and 10 successful validation and plan checks. The compiled grader was 58,988 of 65,536 bytes. The body says live model runs were not run. At commit `ea4560f7` the staged chain gate measures 60,246 bytes.
- #920 changed the Age text so that it states what the chain cases grade, including `second-review-keeps-the-pick`. Its body says no journey was re-run, so the effect on scores is not verified.

## Not verified

No pull request or issue records a live run of the Age chain suite after #936 and #937. The search covered the bodies of #920, #936, #937, #954, and #963, and the issue and pull request lists that match "age" and "chain". The latest dated live runs are from 2026-12-13 and 2026-12-14, before both pull requests (see [chain suite run history](./chain-suite-run-history.md)). Whether the second-review criteria now pass in a live run is unknown.

_Source: Age and Cure source, staged checks, observer, Age chain cases, and pull requests #920, #936, #937, #989 · Updated: 2027-01-02 · Supersedes: nothing_
