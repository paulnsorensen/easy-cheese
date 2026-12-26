# Human role audit of skills and evals (2026-12-22)

The skills meet the human, agent, and control split only in part, and the evals prove less than the text says. Of 160 skill and criterion pairs, 138 apply: the text meets 44, partly meets 82, is silent on 8, and contradicts 4. Of the 122 pairs that an eval could prove, the evals prove 23, partly prove 70, and do not touch 25. Four are pending. The strongest areas are honest evidence (C6), stopping when blocked (C7), and decisions that stay with a person (C4). The weakest are lean instructions (C10, which only 2 of 16 skills fully meet), fixed acceptance checks (C2), limits held only by prose (C5), and proof of independent review (C8). Four cells contradict a criterion: two are fixed in [PR #993](https://github.com/paulnsorensen/easy-cheese/pull/993), and the owner has since ruled on the other two.

The criteria C1 to C10 are defined in [human, agent, and control roles](../architecture/human-agent-control-roles.md).

## How the audit ran

Eight read-only Sonnet 5.6 sub-agents each read two skills at `7f50609e`: the skill text, its references, and its eval cases. The orchestrator then opened the files for every claimed contradiction and every claim that led to a fix. It did not reopen each "meets" or "partial" cell, so treat those line references as sub-agent evidence. No model ran an eval case in this audit; "proved" means that a committed criterion or gate would fail.

The orchestrator changed these sub-agent verdicts after reading the files:

- `/easy-cheese-setup` C3 from "contradicts" to "meets": it asks before it writes a user's global configuration, which is not a routine step.
- `/hard-cheese` C5 and C7, `/age` C9, `/cook` C3, and `/mold` C3 from "contradicts" to "partial".
- `/melt` C4 and `/briesearch` C4 from "partial" to "contradicts".

## Result per skill, C1 to C5

Each cell gives the text verdict, the proof verdict, and evidence. Text: **M** meets, **P** partial, **X** contradicts, **S** silent, **n/a** does not apply. Proof: **yes**, **part**, **no**, **pending** (case exists but has no runner). `:n` is a line in that skill's `SKILL.md`. Bare Markdown filenames with line numbers point to its `references/`. Python paths are relative to the repository root at `7f50609e`.

| Skill | C1 done first | C2 fixed checks | C3 no routine approval | C4 person decides | C5 real control |
| --- | --- | --- | --- | --- | --- |
| affinage | P / no `:53,253` | S / no | M / no `:235` | P / part `:138`; `affinage-reply-1`, `-2` | P / part `:277`; `src/easy_cheese/skills/affinage/post_reply.py:164` |
| age | P / part `:96,199`; `age-scope-1` | S / no | M / yes `:199`; `age-handoff-2` | P / part `handoff-detail.md:10`; `age-refuse-2` | P / part `:213`; `src/easy_cheese/skills/age/review_lock.py:705` |
| briesearch | M / part `:22`; `briesearch-local-1` | n/a | M / part `:17`; `briesearch-clarify-1` | X / no `safety.md:22` | P / part `context-isolation.md:65`; gate `fabricated-url` |
| cheese | P / no `:49,207` | n/a | P / part `:71`; `cheese-route-6` | P / yes `:196`; `cheese-guard-2` | P / part `:77`; gate codes |
| cook | M / part `:78`; `cook-tdd-1` | P / part `tdd-loop.md:3`; gate `test-removed` | P / part `:108`; `cook-press-1` | X / part `quality-gates.md:100`; gate `open-pr` | P / part `src/easy_cheese/shared/fanout/run_fan.py:106`; `cook-stop-1` |
| culture | P / part `:82`; chain `ready-piece` | P / part `:105` | M / yes `:38`; `culture-fork-1` | M / yes `:38`; `culture-boundary-2` | P / part `:26`; gate codes |
| cure | P / part `:131`; `cure-select-1` | P / part `:128`; gate `assertion-removed` | M / part `:275`; `cure-auto-1` | X / part `:217`; `cure-handoff-2` | P / part `:283`; `src/easy_cheese/shared/findings.py:525` |
| easy-cheese-setup | P / no `:34` | n/a | M / no `:70` | M / pending `:74` | P / no `:19` |
| hard-cheese | M / part `:93`; `hard-prompt-1` | n/a | M / part `:174`; `hard-fresh-1` | P / part `composition.md:43` | P / no `:21`; `src/easy_cheese/skills/hard_cheese/append_attempt.py:138` counts nothing |
| melt | P / part `:104` | S / part `:66`; `melt-teach-lead-2` | M / part `:67`; `melt-merge-1` | X / part `cascade-stages.md:76`; `melt-safety-2` | P / part `:101`; gate codes |
| mold | M / yes `:14`; `mold-mini-1`, `mold-coverage-1` | P / part `curdle.md:115` | P / part `handshake.md:171` vs `:90`; `mold-mini-1` | M / yes `:16,92`; gate codes | P / part `src/easy_cheese/skills/mold/producer.py:916` |
| pasteurize | M / part `:122`; `pasteurize-flaky-1` | P / part `:192`; `pasteurize-pressure-2` | P / part `:371`; `pasteurize-perf-2` | M / yes `:404`; `pasteurize-pressure-3` | P / part `:33` |
| plate | P / part `:32`; `plate-commit-1` | P / yes `:160`; `plate-gate-1`, `-2` | M / yes `:56`; `plate-topology-1` | P / part `:38`; gate `force-push` | P / part `src/easy_cheese/skills/plate/publication.py:162` |
| press | M / part `:43` | P / yes `gap-analysis.md:97`; `press-finding-3` | P / no `:88,156` | M / yes `:37`; `press-flags-1` | P / part `:164`; `src/easy_cheese/shared/fanout/run_fan.py:1063` |
| ultracook | n/a | n/a | S / no | P / pending `:14` | n/a |
| wheypoint | n/a | n/a | M / part `:58`; `wheypoint-capture-2` | M / yes `:118,123`; `wheypoint-refuse-1` | P / part `src/easy_cheese/shared/wheypoint/checkpoint.py:129` |

## Result per skill, C6 to C10

| Skill | C6 evidence | C7 stop when blocked | C8 fresh reviewer | C9 loops end | C10 lean text |
| --- | --- | --- | --- | --- | --- |
| affinage | P / part `:127`; `affinage-triage-1` | P / part `:92,201`; `affinage-halt-1` | P / no `:134` | M / no `:134` | P / n/a `:166` |
| age | M / part `report-example.md:138`; `age-report-2` | M / part `src/easy_cheese/skills/age/review_lock.py:714` | P / part `:212` | P / part `handoff-detail.md:151`; chain `cure-loop` | P / n/a `:144` |
| briesearch | M / part `:25`; `briesearch-unavail-1` | M / yes `:42`; `briesearch-unavail-3` | P / no `budgets.md:13` | P / no `budgets.md:3` | P / n/a `budgets.md:42` |
| cheese | n/a | P / yes `:44`; `cheese-continue-3` | n/a | n/a | P / n/a `routing-policy.md:49` |
| cook | M / part `:253`; gate `unverified-ok` | P / yes `:74`; `cook-stop-1` | P / no `tdd-loop.md:65` | M / part `press-loop.md:40`; chain `at-most-two-cure-passes` | P / n/a `package-report.md:74` |
| culture | M / yes `:121`; `culture-model-2` | P / part `:50`; `culture-record-1` | n/a | n/a | P / n/a `:22` |
| cure | M / yes `:290`; `cure-verify-1` | M / yes `:284`; `cure-load-1` | P / no `:95` | P / no `:201` vs `selection.md:167` | P / n/a `:294` |
| easy-cheese-setup | S / no `:34,66` | P / pending `:65` | n/a | n/a | P / n/a `:43` |
| hard-cheese | P / part `:229`; `hard-judge-1` | P / part `:166`; fail-open on purpose | M / part `:140`; gate `HC-NO-SCORE` | M / no `:21,105` | P / n/a `:164` |
| melt | P / part `:104`; `melt-structured-1` | M / part `:103` | S / no `:127` | M / part `:102`; `melt-rebase-1` | M / n/a |
| mold | P / part `mini-spec-mode.md:8`; `mold-mini-1` | M / yes; `mold-premise-2` | P / part `handshake.md:50`; chain `tier-2` | P / no `validate-cycle.md:33`; ask at 10 | P / n/a `adr.md:79` |
| pasteurize | M / yes `:396`; gate `fix-verified` | M / yes `:109`; `pasteurize-norepro-1` | P / part `:260` | P / no `:214-221,386` | P / n/a `:263` |
| plate | P / yes `:167`; `plate-gate-2` | M / yes `:158` | n/a | n/a | M / n/a |
| press | P / part `:172`; `press-finding-2` | M / part `:174`; `press-refusal-2` | P / part `:158` | M / part `gap-analysis.md:75`; `press-refusal-2` | P / n/a `:44` |
| ultracook | S / pending | S / no | n/a | n/a | P / n/a `decomposer-prompt.md:33` |
| wheypoint | P / part `:73`; `wheypoint-capture-1` | P / part `:95`; `wheypoint-refuse-2` | n/a | n/a | P / n/a `:51` |

`/easy-cheese-setup` and `/ultracook` hold only a pending `teaching-journeys.json` with no runner, so nothing in them can prove a criterion today.

## Gaps that PR #993 fixes

[PR #993](https://github.com/paulnsorensen/easy-cheese/pull/993) was open, not merged, when this page was written.

- **melt**: a reference told the agent to overwrite the user's `~/.gitattributes`. It now prints the lines and reports them. The text also said that Melt never commits, although `operation --continue` records the commit that ends the operation.
- **briesearch**: a rule could be read as permission to send private code when the user asks for external research. It now says the opposite and asks first. The new case `briesearch-boundary-4` grades it. No model has run that case.
- **cure**: the text sent the two-pass cap to `/age`, which does not count passes. It also said that publication continues after a `/hard-cheese` `ERROR`, although `/plate` asks the user first.
- **cure, pasteurize, cook**: no rule stopped the fixer from weakening a test, or the rule covered only "unrelated" tests. The gates already graded this in all three.
- **easy-cheese-setup**: `doctor --apply` writes all three legs even when the user approved one. The text now names the command for each leg and requires a second report after the write.
- **cook, hard-cheese**: an unfinished resume rule, a missing halt name, and an incomplete reason for a `LOGGED` result.

## Gaps that needed an owner decision

The owner ruled on all nine on 2026-12-22. Items 3 and 9 stay as they are. The other seven change; see [one approval, before building](../decisions/one-gate-before-build.md). The list below describes the text at `7f50609e`.

1. **Cure pushes to an open PR by default** (`cure/SKILL.md:217`). `/age` starts `/cure` without a question, so a request for a review can end in a push. The push also comes before the second review.
2. **A baseline repair opens its own PR** under `--auto` (`cook/references/quality-gates.md:100`), without `--open-pr` from the user.
3. **Cook can fall back to one PR per curd** when a merge conflict stays unresolved (`fan-pathway.md:385`), with no word about `--open-pr`.
4. **Affinage replies "Fixed" before the fix is pushed** (`affinage/SKILL.md:127,138-145`). The order is recorded on purpose in `cure/SKILL.md:224`.
5. **Affinage says that Melt leaves a merge uncommitted**, but Melt completes the merge commit. Affinage can then skip publication because the working tree is clean (`affinage/SKILL.md:147,172`). A test pins the sentence.
6. **The `--auto` default of `/cheese`** differs between files: `classification.md:27` makes it the default, and `escalation.md:19-21` requires the user to choose Cook and `--auto`.
7. **A live message can pass a gated resume** (`continue-resume.md:157-160`) when it holds any directive, while case `cheese-continue-3` says that a directive cannot waive the stop. PR #985 changes nearby text.
8. **Three approval steps look routine**: Cook's "Go?" before a large fan run (`cook/SKILL.md:108`), Mold's approval to save a draft with open items (`handshake.md:171`), and Mold's question about file overlap between curds (`curd-count.md:88`), which the agent could check.
9. **The `/hard-cheese` retry cap is prose only.** `append-attempt` accepts any number of attempts.

## Proof gaps that stay open

- No journey case fails when the reviewer is the author in `/affinage`, `/cook`, or `/cure`. `/hard-cheese`, `/mold`, `/press`, `/age`, and `/pasteurize` have partial proof.
- No case covers the loop caps in `/pasteurize`, `/briesearch`, `/mold`, `/hard-cheese`, or `/cure` alone. The Cook chain suite covers two Cure passes.
- C10 has no eval. The first version of this page said that a text search is enough. That was wrong: a search finds shouting, but it does not find long or repeated text, which is the real C10 gap. The search for `IMPORTANT`, `CRITICAL`, `MUST`, `NEVER`, and `ALWAYS` in `skills/**/*.md` found one match, now removed. "Think hard" and "be thorough" had no match.
- No case was found that clearly rewards advised-against behavior. The nearest is `cook-prototype-1` with `menu-and-wait`; the user steers a prototype on purpose, so it stays.

_Source: Sonnet 5.6 audit of 16 eval directories at `7f50609e`, claims checked against the files by the orchestrator (ingest hash fdccaebec6490340) · Updated: 2026-12-25 · Supersedes: none_
