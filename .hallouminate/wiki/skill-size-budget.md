# Skill size budget

Measure a `SKILL.md` body in **estimated tokens, not lines**. Lines are a
misleading unit for easy-cheese because our skills carry dense protocol
prose at a median ~95 bytes/line, roughly double the line density of
Anthropic's own skills. Every easy-cheese skill passes the published
500-line rule; six exceed Anthropic's 5k-token ceiling and **eight exceed
this repo's own 3,600-token budget** on the same bodies.

## The published limits

Two are hard (the platform validator rejects the skill); the rest are
recommendations.

| Limit | Value | Kind |
|---|---|---|
| frontmatter `name` | 64 chars | **hard** |
| frontmatter `description` | 1024 chars | **hard** |
| Claude Code listing truncation of `description` + `when_to_use` | 1536 chars | hard in-listing, tunable via `skillListingMaxDescChars` |
| `SKILL.md` body | under 500 lines | recommendation |
| `SKILL.md` body (Level 2 load) | under 5k tokens | recommendation |
| reference nesting depth | one level from `SKILL.md` | recommendation |
| table of contents in a reference file | required above 100 lines | recommendation |
| total bundled content | no practical limit | explicit non-limit |

Sources: [best-practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices),
[overview](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview),
[code.claude.com/docs/en/skills](https://code.claude.com/docs/en/skills).

The 1024-char `description` cap is the only one currently enforced here
(`.github/scripts/validate_skills.py:38`).

## The three load levels

Anthropic names three, with distinct context costs. The four-directory
skill layout in [architecture](./architecture.md) is the *file shape*;
these are the *load events*, which is what actually costs context.

| Level | What | When it loads | Cost |
|---|---|---|---|
| 1 — Metadata | frontmatter `name` + `description` | always, for every installed skill | ~100 tokens each |
| 2 — Instructions | the `SKILL.md` body | on trigger | target under 5k tokens |
| 3+ — Resources | `references/`, `scripts/`, `assets/` | only on an explicit link from `SKILL.md` | zero until accessed |

Level 3 has **no auto-discovery**. A file the body never links is a file
the model never reads — which makes an orphaned reference dead weight,
not lazy-loaded detail.

## What Anthropic actually ships

Measured on a clone of [`anthropics/skills`](https://github.com/anthropics/skills)
at `b29e7cf65e5cb78a5ac33d582270551bc74a14eb` (2026-07-24): n=17, min 32
lines, **median 129**, max 546 (`claude-api`). Only one skill exceeds
500 lines. `skill-creator` — Anthropic's own authoring skill — sits at
485 and states the rule verbatim at `skills/skill-creator/SKILL.md:86-98`.

Median 129 against a 500 ceiling means the ceiling is a backstop, not a
target.

## Our measurement

16 skills, 2026-07-27, as the gate measures them: body only (frontmatter
excluded), estimated tokens = body bytes ÷ 4. Bold exceeds this repo's
3,600-token budget.

| Skill | lines | ~tokens | ref files |
|---|---|---|---|
| cook | 324 | **9,099** | 4 |
| age | 379 | **8,736** | 9 |
| affinage | 287 | **7,953** | **0** |
| cheese | 173 | **5,543** | 13 |
| mold | 175 | **5,357** | 12 |
| cure | 203 | **5,130** | 2 |
| wheypoint | 231 | **4,570** | 0 |
| pasteurize | 237 | **4,234** | 1 |
| hard-cheese | 196 | 3,085 | 2 |
| plate | 246 | 3,078 | 5 |
| culture | 84 | 2,521 | 0 |
| press | 125 | 2,339 | 1 |
| melt | 166 | 2,178 | 1 |
| briesearch | 87 | 2,064 | 7 |
| easy-cheese-setup | 42 | 760 | 0 |
| ultracook | 17 | 410 | 7 |

Every skill clears 500 lines. Eight exceed the 3,600-token budget; six of
those also exceed Anthropic's 5,000 ceiling. `affinage` is the sharpest
case — ~8k tokens with **zero** reference files, so none of its bulk is
deferrable without new files. The tightest compliant skills,
`hard-cheese` and `plate`, hold only ~515 tokens of headroom.

Two structural findings the line rule cannot see:

- **20 reference files link to other reference files**, violating the
  one-level-deep rule. The documented failure mode is a partial read —
  the model `head`s the first file in a chain and silently misses the
  tail.
- **6 reference files are orphaned** (linked from no `SKILL.md`
  anywhere), and **10 of 16 `SKILL.md` files have no `## References`
  section**, so their reference files carry no stated read-trigger.

Cross-skill linking is legitimate here — `skills/briesearch/SKILL.md`
links `../cheese/references/formatting.md` — so an orphan check must run
**repo-wide**. Scoped per-skill it produces 12 false positives.



### Gotcha: `cook` sits at the ceiling, so merges tip it (2026-09-10)

`skills/cook/SKILL.md` on `main` measures ~3595 tokens. Two branches that each add a few lines pass CI alone and fail `validate_skills.py` after the merge (PR #657 merge hit 3703). Trimming is constrained: ~340 exact sentences from cook's body are pinned by `tests/python/test_cook_prose_contract.py`, `test_plate_contract.py`, and `test_docs_emphasis_guard.py` (the last requires markdown-link form for `code-intelligence-routing.md`). Before merging prose into one sentence, grep the tests for the exact old wording. Long-term fix: move a section (Handoff slug or Auto mode) into `references/` and re-pin the tests there.

`skills/pasteurize/SKILL.md` is in the same state. After the same-cause report step (2026-12-28), each of the two bodies had fewer than 10 bytes left. Both gained room on 2026-12-31 (see the two sections below). A new rule for either skill goes in a reference file, and the body holds only a short cue that says when to read it.

The wording of that cue decides the behavior. Cook's cue first said "find same cause elsewhere". Live runs of `cook-scope-3` (2026-12-30) found the other instance, but 0 of 2 replies fully met the recommendation criterion: a recommended repair, and a statement that the user decides. With the recommendation rule only in `references/package-report.md`, 1 of 2 met it. With the cue changed to "recommend same-cause fixes", 4 of 4 met it (PR #1057). Name the required result in the cue, not only the search. These are spot checks with two to four attempts, not a suite baseline. After that change, the Cook body had 0 bytes left.

### Cook: the typed handoff moved to a reference (2026-12-31)

The Cook body now measures 13,888 bytes (~3,472 tokens). The limit is 14,403 bytes, so 515 bytes are free. Before the move it measured 14,403 bytes, with 0 free.

The typed-result block of `## Handoff slug` moved to `skills/cook/references/typed-handoff.md`. The block holds the `write-handoff-artifact` call, the `--body-file` rule, the planner-request rule for a replan or a specification failure, and the note that `phase` and `next` route only the legacy handoff file. The sentences moved without a change. Only the link to `fan-pathway.md` changed, because the file is now in `references/`.

This block was the choice for three reasons:

- Only a fan run, a replan, or a specification failure needs it. The move defers the read; it does not only relocate the tokens (see the next section).
- The slug schema and the rules for each key stay in the body, because every run writes the slug. The heading `## Handoff slug` and its inbound links did not change.
- No open pull request edited the block. #1017, #1054, and #1056 edit Contract, Phase entry, Inputs, and Fan pathway.

The body cue names the trigger (a fan run, a replan, or a specification failure) and the result: write the typed result with `write-handoff-artifact`, `--grounded` paths and `--body-file`, and use `--next mold` with the planner-request payload for a replan or a specification failure. The cue says "the typed result", as the moved sentence said "a typed fan result", so that a single-coder run does not read the writer call as a rule for every run. `tests/python/test_cook_prose_contract.py` pins the cue against the body and the moved sentences against the reference file. `tests/python/test_wheypoint_phase_rehydration.py` checks `--grounded` in both files.

No live eval ran for this move, so its effect on agent behavior is not measured. No journey case grades the typed fan result: the fan pathway is out of scope offline, and the judge cannot see `.cheese/` files. `cook-wave-1`, `cook-wave-2`, and `cook-wave-3` are the only fan cases, and they do not exercise the read: each request forbids a start, and the case grades only the stated dispatch plan. `cook-handoff-1` and `cook-handoff-2` guard the single-coder slug, which must not change. `chain-cook-auto-chain-2` holds a specification conflict, but it grades the stop report, not the planner-request. A case that measures the move needs a host with sub-agents and a judge that can read `.cheese/cook/<slug>.md`.

If the body needs more room, the rest of `## Handoff slug` is about 1,700 bytes. Moving it would make every run read a reference file to write the slug, so it relocates tokens and adds a step that an agent can skip. `skills/pasteurize/SKILL.md` did not change in this move; the next section records its own move.

### Pasteurize: the investigation-request fields moved to a reference (2026-12-31)

The Pasteurize body now measures 13,958 bytes (~3,489 tokens). The limit is 14,403 bytes, so 445 bytes are free. Before the move it measured 14,396 bytes, with 7 free.

The field table of `## Inputs` moved to `skills/pasteurize/references/investigation-request.md`. The table names the six fields of an investigation request: `source`, `source_ref`, `symptom`, `expect_exit`, `expect_output`, and `mode`. The rows and the sentence that introduces them moved without a change.

This table was the choice for three reasons:

- Only a request from Affinage, Cheese, or Cook needs it. A bug report from the user never reads the file, so the move defers the read.
- The rules that act on the fields stay in the body: the acceptance of an investigation request, the stop after Phase 2 for `mode: investigate`, and the three return values. The same-cause step cue in Phase 6 did not change.
- No test, eval case, or other skill named the table. One open pull request, #1065, rewrites the sentence above the table, so its rebase must keep the link and the cue.

The body cue is: "An investigation request uses [these fields](references/investigation-request.md). Read that file when you receive one." The first sentence keeps the words of the sentence that it replaces, so the scope stays "an investigation request". The second sentence names the trigger and the action. `tests/python/test_pasteurize_investigation_request.py` pins the cue and the kept rules against `## Inputs`, and the moved rows against the reference file.

No live eval ran for this move, so its effect on agent behavior is not measured. No journey case can measure it: `skills/pasteurize/evals/journeys.md` lists the `mode: investigate` request as out of scope offline, because it needs the calling skill.

If the body needs more room, the next candidates cost more. The `debug-tag-sweep` notes in Phase 6 (about 400 bytes) and `### No usable loop` (about 380 bytes) hold rules that every fix run or a stopped run needs, so a move there adds a read that an agent can skip.

## Splitting without routing does not save tokens

Across 55,315 public skills, arXiv 2603.29919 (SkillReducer) finds that
reference files are "loaded in full regardless of task relevance" absent
explicit per-file trigger metadata (Finding F3). The same survey finds
only 38.5% of skill body content is actionable.

The consequence for authoring: moving prose into `references/` buys
nothing unless `SKILL.md` also states *when* to read the file. A bare
split relocates the tokens; it does not defer them.

Caveat — single paper, self-designed benchmark, no independent
replication found. Its descriptive statistics are solid; its causal
claim that compression *improves* quality (+2.8%) is weak evidence.

## Reconciling with the authoring reference

**Resolved 2026-07-27 — the repo budget was restated in tokens, tighter
than the platform ceiling.** The authoring reference (then at
`skills/cheese/references/skill-authoring.md`, since relocated to
`.agents/skills/skill-authoring/SKILL.md` — see
[[cheese-kernel-shared-refs-001]] ADR-001a)
previously set the budget at "roughly 80-150 lines" and argued against a
hard cap. Its provenance decided it: the figure entered in PR #138
(`e70d8500`, 2026-06-23) as a loosened adaptation of Matt Pocock's
\<100-line cap for his own skills repo — never derived from measuring
this repo, and read by nothing (all three inbound links cite that file
for the Iron Law template, not the size budget). An unmeasured, unread,
third-hand number does not outrank measurement.

Converted at this repo's measured median body density of **95 bytes/line**,
150 lines is ~3,560 tokens. The gate therefore targets **3,600 tokens**,
deliberately below Anthropic's 5,000 ceiling, and
`skill-authoring.md` § Size budget now states that figure. 8 of 16 skills
are over it and grandfathered; the tightest compliant skills
(`hard-cheese`, `plate`) hold ~515 tokens of headroom.

> ⚠️ Conflicts with `.agents/skills/skill-authoring/SKILL.md` § Authoring
> review checklist:
> the authoring checklist says references are "one level deep" and then
> that "two levels is the maximum depth" — self-contradictory in its own
> text. Anthropic states one level. The 20 measured violations are only
> violations under the one-level reading. Needs human resolution.

## Enforcement

Gated in CI as a self-tightening ratchet rather than a flat cap, at
`TARGET_TOKENS = 3600` — see [[skill-size-ratchet-001]],
[[skill-size-ratchet-002]], [[skill-size-ratchet-003]].

The budget itself lives in `.agents/skills/skill-authoring/SKILL.md`
§ Size budget, which is the authoring-facing statement of the same number;
this page is the evidence behind it. Baselines are recorded in
`.github/skill-budgets.json` and regenerated only by
`just update-skill-budgets`, which clamps each entry to
`min(measured, prior)` so regeneration can lower a pin but never raise one.

_Source: /briesearch on Agent Skill sizing + direct measurement of anthropics/skills and this repo · Updated: 2026-07-27_
