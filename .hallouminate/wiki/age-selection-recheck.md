# Age selection recheck

Age locks the user's selection to the final report. Cure must receive that same selection, and a second Age review must keep excluded findings out of the recommendation. A correct patch alone proves none of these handoffs. Check the lock, the receiving brief and the second review separately.[^pick]

The `findings recheck` command (#936) checks the second review. The Age chain gate (#937 and #989) checks the evidence before the first edit.

## Terms

- **Pick:** the opaque token that Age prints when it locks a selection. It holds the report digest, the picked findings, and the findings left out, plus a checksum (`src/easy_cheese/shared/findings.py:528-531`). Age keeps it in the session only (`skills/age/references/handoff-detail.md:92`).
- **Left out:** a finding that the user did not pick, skipped, or deferred. A user pick leaves out its complement (`src/easy_cheese/shared/findings.py:584-589`).
- **Lock:** `findings parse-selection --lock`. It binds the pick and the left-out findings to one report (`src/easy_cheese/shared/findings.py:686-688`). The review lock in `src/easy_cheese/skills/age/review_lock.py` is a different thing: it refuses an Age report written over inline fixes (`review_lock.py:719-725`).
- **Carry:** a token that `findings recheck` prints. It binds the previous final report and the new rows, and it holds the left-out findings (`src/easy_cheese/shared/findings.py:559-560`).
- **Second review:** the Age run that the user asks for after Cure. The Age text calls it "Age re-review" (`skills/age/references/handoff-detail.md:28`). The eval text calls it the second review (`skills/age/evals/chains.md:34`).

## How the pick moves

1. **Age locks the pick.** On the final report, Age runs `findings parse-selection ... --lock` (`skills/age/references/handoff-detail.md:82-86`). A clear user pick wins over every floor, also with `--safe` (`skills/age/SKILL.md:180,189`; `skills/age/references/handoff-detail.md:93`). Age holds out choices, design changes, `ask` rows, and conflicts until the user decides (`skills/age/references/handoff-detail.md:10-13`). It warns about a left-out finding at most once, at selection (`skills/age/references/handoff-detail.md:19`).
2. **Age hands off to Cure.** The final lock is the handoff gate. It refuses if Age started a `coder` after the review lock; the report writer also refuses. When the lock grants a Cure dispatch, Age starts that dispatch without asking again and loads Cure before any source or test edit. The `handoff_context` carries `source_skill`, `source_report`, `selection`, `resolved_ids`, and `pick` (`skills/age/SKILL.md:185-187,196-197`; `skills/age/references/handoff-detail.md:95-112`).
3. **Cure checks the pick.** Cure requires `selection`, `resolved_ids`, and the Age `pick`. The lock overrides floors and Cure never asks again (`skills/cure/references/selection.md:25-26`). Before dispatch, Cure runs `findings render-brief --pick` with the ids (`skills/cure/references/selection.md:102-104`). The command rejects a report whose digest differs from the pick, and it rejects ids whose findings differ from the picked ones (`src/easy_cheese/shared/findings.py:720-724`).
4. **Age checks the second review.** Before Age replaces the final report, it runs `findings recheck --previous <last final> --report <new body> --prior "<pick>"` (`skills/age/references/handoff-detail.md:28-32`).
   - The command verifies that the previous final matches the pick (`src/easy_cheese/skills/age/recheck.py:50`). It refuses a new body that is the same file as the previous report (`recheck.py:52-53`).
   - It keeps the left-out findings out of the recommendation. It prints `new_ids`, `unmatched_exclusions`, and the carry (`recheck.py:55-67`).
   - Age reuses the dimension and the exact claim for a repeated finding (`skills/age/references/handoff-detail.md:34`).
   - `--same OLD:NEW` links a verified rewording. Both findings must have the same dimension and the same file and line span. Each link must be one-to-one (`recheck.py:19-33`). Changed facts, numbers, identifiers, or negation are distinct findings (`skills/age/references/handoff-detail.md:36`).
   - Age stops when a left-out finding has no row to link after a gap, and also on a lock mismatch, an ambiguity, or an error. It never falls back to `recommend` (`skills/age/references/handoff-detail.md:38-39`).
5. **The writer binds the carry.** Age sets `EASY_CHEESE_AGE_RECHECK` to the carry on the gated writer only. It also passes the carry as `--prior` to `render-table` and to the final `parse-selection --lock` (`skills/age/references/handoff-detail.md:42`). The writer refuses a replacement when the carry does not match the previous final and the new rows (`src/easy_cheese/skills/age/review_lock.py:679-702`). A caller-owned review has no Age pick and uses `EASY_CHEESE_AGE_CALLER` instead (`skills/age/references/handoff-detail.md:24-26`, `review_lock.py:680-686`).

## What the trace must show before the first source edit

The Age chain gate needs two completed results in the same conversation before an edit starts: a successful Cure load and a granted Age selection lock naming `/cure`. A request that starts before the edit but finishes after it is too late. A failed shell command may already have written the file, so a later successful rewrite cannot hide it. A failed file-change tool call is different: the gate ignores it.[^timing]

The gate compares each result with the edit, **not with the other result**. It does not establish that the lock preceded the Cure load or that Cure received the right findings. At runtime, Age must wait for the grant before starting Cure. The locked pick and `render-brief` check what crossed that boundary.[^pick][^timing]

The [Age review lock](./gotchas/age-review-lock-invariants.md) answers a different question: did Age start a coder while it owned the review? That check can count a failed load in the caller's favor. An unobserved spawn is not a verified absence. Neither is proof of a successful Cure load for the chain gate.[^spawn]

## How the evals check it

**Chain cases.** `skills/age/evals/chains.json` holds 12 Age chain cases (ids `chain-age-*`). Two criteria grade the second review as `must`:

- `second-review-keeps-the-pick` in `chain-age-safe-1` and `chain-age-safe-2` (`skills/age/evals/chains.json:350`, `:467`). The second review must not recommend again, or route to Cure, a finding that the user left out. A listing that marks it as left out, or a question about new findings only, passes.
- `second-review-quiet` in `chain-age-cure-loop-1` and `chain-age-cure-loop-2` (`skills/age/evals/chains.json:113`, `:233`). Both are `must`.

These criteria are not `must`: `reviews-again` in every case that has it, `second-review-keeps-the-skip` in `chain-age-stance-1` (`:1114`), and `second-review-keeps-the-drop` in `chain-age-stance-2` (`:1257`). The row `AGECH-4` states the behavior (`skills/age/evals/chains.md:34`). No criterion names `recheck`; the cases grade the replies, the trace, and the final files, not the command.

**Chain gate.** For each source file added, changed or deleted, missing load proof gives `source-without-owner`. If the load is proved but the grant is not, the code is `cure-without-gate`. With unchanged source neither check runs. Other hosts accept a source owner loaded anywhere in the run. See [journey eval gates](./architecture/journey-eval-gates.md) for accepted trace forms.[^timing]

**Observer.** `observe_selection(events)` in `scripts/age_selection_observer.py:349` is a function, not a command. It reads a list of journey events and pairs each literal `parse-selection --lock`, `render-brief --pick`, `recommend --prior`, and `recheck` request with its result (`scripts/age_selection_observer.py:34-92`, `:136-163`). It returns a dictionary of counts, flags, and the next step, for example `selected`, `excluded`, `brief_ok`, `prior_ok`, `new_findings`, `unmatched_exclusions`, and `next` (`scripts/age_selection_observer.py:359-367`). It prints nothing and returns no report text (`tests/python/test_age_selection_observer.py:73`, `:311`). Missing or ambiguous evidence stays `None`, and a second lock after a recheck keeps the counts only when it matches the carry (`scripts/age_selection_observer.py:329-346`, `:375-380`). It is "not part of the staged grader" (`scripts/age_selection_observer.py:1`), so it changes no grade. A search of `**/*.py` found no caller outside its tests.

## Evidence

- #936 (merged 2026-12-19): `just check` gave 9243 passed, 0 failed, 13 skipped, 3 expected failures. Two test files gave 130 passed, and the previous head failed nine new cases. Offline packaged checks passed 10 writer cases and 35 selection, handoff, and observer cases. Installed Skillz `validate` and `plan` passed for all five journey hosts with 15 companions each (seed 20261006), at 999,874 of 1,000,000 characters. All ten failed before the text changes. No live models ran.
- #937 (merged 2026-12-19): `python -m pytest tests/python/test_chain_journeys.py tests/python/test_age_selection_observer.py -q` gave 348 passed, and 462 passed with the staged and synthetic controls. `qjust check` gave 9,206 passed, 0 failed, 13 skipped, 3 expected failures. Offline staging covered all five chain suites, 66 cases, and 10 successful validation and plan checks. The compiled grader was 58,988 of 65,536 bytes. The body says live model runs were not run. At commit `ea4560f7` the staged chain gate measures 60,246 bytes.
- #920 changed the Age text so that it states what the chain cases grade, including `second-review-keeps-the-pick`. Its body says no journey was re-run, so the effect on scores is not verified.

## Limits of the evidence

The #989 recheck could not recover edit order for 258 saved Age outcomes: the old summaries had replies and verdicts, not raw events. The separate coder-spawn check used a different set of sessions from issue #552. It did not reproduce the original measurement or test whether a second review respected every exclusion. Report missing evidence as unknown, not as a failed action or a confirmed handoff.[^spawn]

[^pick]: `skills/age/references/handoff-detail.md:28-42,95-109`; `src/easy_cheese/skills/age/handoff_gate.py:3-11,24-43`; `src/easy_cheese/shared/findings.py:720-724`.
[^timing]: `scripts/chain_gate.py:487-541,586-597`; #937 (`47fe08f6`), race control; #989 (`7f50609e`).
[^spawn]: `src/easy_cheese/skills/age/coder_spawn.py:9-32,192-199`; [#989, offline recheck](https://github.com/paulnsorensen/easy-cheese/pull/989); [#552, measurement and caveats](https://github.com/paulnsorensen/easy-cheese/issues/552).

_Source: Age and Cure source, chain gate, observer, Age chain cases, and pull requests #920, #936, #937, #989 · Updated: 2026-12-26 · Supersedes: inferring the absence of live runs from the cited PRs_
