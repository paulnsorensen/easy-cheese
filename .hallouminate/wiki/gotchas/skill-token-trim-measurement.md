# Skill token trim measurement

A live run cannot confirm a small token cut in a skill, and a prose trim can lower quality. Count the saving statically, and use the live run only as a quality guard. Revert on a quality drop that repeats.[^1]

## What the December 2026 comparison showed

Four skills were compared, old text against new text, with two skillz baselines per skill and `scripts/compare_skill_runs.py`. Model `sonnet`, judge `opus`, effort `medium`, Claude Code harness, two trials per case and arm.

| Skill | Change | Quality | Live task input tokens | Outcome |
|---|---|---|---|---|
| `/plate` | Branch-only text moved to two new reference files, −873 tokens on the common path | 8 failed trials of 20 in both arms | +11.9 % | Tie; cost claim is static only |
| `/cheese` | Body trimmed by 695 tokens: input list, `## References` list and `--continue` rules moved or removed | 3 failed of 26 old; 16 failed of 52 new (two replicates) | −0.2 % and −5.3 % | Reverted |
| `/age` | `dimensions.md` split into a kernel and 17 rubric files | 17 perfect trials of 24 in both arms | +4.3 % | Tie; saving is in the assigned-subject path |
| `/mold` | Repeated text cut from the body and four references, −956 tokens over five files | 1 failed trial of 18 in both arms; mean score 0.833 and 0.834 | −6.6 % | Tie; cost claim is static only. Compared on 9 development cases of a 15-case subset |

## Why live tokens do not show a small cut

- A trial of `/plate` uses 230,000 to 840,000 cumulative input tokens. An 873-token cut is about 3 % of a trial.
- The same case in the same arm differs by up to 60 % between two trials. The change per case between arms ran from −31 % to +100 %.
- The total is driven by the number of turns, not by the size of the skill text.

A cut shows in a live run only where both arms behave the same. In `/cheese`, four cases passed every trial in both arms, and their tokens fell 8 %.

## Why a prose trim is not free

The `/cheese` trim removed text that looked like a duplicate. Failed trials rose from 12 % to 31 %. No failure traced to one removed line, and the same failure types occur with the old text, only less often. Treat a list that repeats a pointer, or a rule that repeats a reference, as load-bearing until a comparison shows otherwise.

## How to compare

1. Count the tokens on each path through the skill (bytes / 4), old and new.
2. Validate the cases offline with the `validate` command in [journey case authoring](../architecture/journey-case-authoring.md) § 6. The December runs also staged one recorded pass and one recorded fail example per case. Pull request 1027 retired those examples and their stager, so a case now uses declared checks.
3. Run one reviewed skillz baseline per tree with the same draft, seed, models, effort and harness. State the budget first; run the old arm first to learn the price.
4. Run `python3 -I scripts/compare_skill_runs.py OLD/run.json NEW/run.json`. Read failed trials and correct outcomes first.
5. A tie in quality with a lower static count ships. A drop means one more replicate of the new arm; a drop that repeats is a revert.

## Limits of the tools

- skillz has no case selection for a baseline, so a large suite can exceed a budget. `/mold` gives 24 or more development cases at every seed.
- A finished run keeps no record of the files that a trial read.
- The call estimate is two to three times the actual calls, and there is no cost figure.
- An update of the installed skillz runner between two arms changes the review hash, and the second arm stops with `review-changed`. Run both arms on one build. The `/mold` new arm ran on the earlier build, extracted from the skillz `dist` branch; it gave the same `engine_hash` as the old arm.

[^1]: Run records under `/var/tmp/ec-tokencost/run/` on the owner's host, 2026-12-27; pull requests 1023, 1024, 1026 and 1032 of `paulnsorensen/easy-cheese`; issues 911 to 921 and 924 of `paulnsorensen/skillz-that-grillz`.
