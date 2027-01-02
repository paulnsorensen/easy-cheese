# Ultracook runtime retirement

This repository no longer ships the `/ultracook` skill. Its published Python runtime was retired first; the redirect stub directory `skills/ultracook/` was then removed after 90 days without use. No install manifest lists an `ultracook` skill, and no Ultracook archive is built or shipped.[^1]

## How `/ultracook` resolves now

`/cheese` owns the redirect. Its routing table resolves `/ultracook <slug-or-path>` to `/cook <slug-or-path>` and carries `--open-pr`, `--resume`, `--auto`, `--safe`, and `--hard` forward.[^2]

A fresh installation holds no skill of that name. Send the request through `/cheese`, or run `/cook` with the same arguments.
An installation that copied the skills before the removal keeps its `ultracook` stub until someone deletes that copy. The stub still redirects to `/cook`.

## Where the references moved

The seven fan-out templates and schemas moved from `skills/ultracook/references/` to `skills/cook/references/` with the same file names:

- `curd-prompt.md`
- `decomposer-prompt.md`
- `manifest-schema.json`
- `pr-plan-schema.json`
- `pr-planner-prompt.md`
- `spawn-primitive-reference.md`
- `wiring-prompt.md`

No `SKILL.md` links these files, so all seven are entries in `orphaned_references_allowlist` in `.github/skill-budgets.json`. Before the removal, the stub linked `curd-prompt.md` and `manifest-schema.json`, and the other five were already entries. At the removal, a link from `skills/cook/SKILL.md` needed a trim first, because that body measured exactly 3,600 tokens, the budget.[^3] For the current room in that body, see [skill size budget](../skill-size-budget.md).

Tests that read the whole `skills/cook/references/*.md` corpus now also read the five moved Markdown templates. `tests/python/test_plate_contract.py` excludes `pr-planner-prompt.md` from its prose corpus for that reason.

## What did not change

Runtime names keep the old word. The manifest path stays `.cheese/ultracook/<slug>/manifest.yaml`. The `ultracook` phase stays in `src/easy_cheese/shared/paths.py`, and `SOURCE_OWNERS` in `src/easy_cheese/skills/age/coder_spawn.py` still names it. Schema ids are unchanged.[^4]

`scripts/runtime_gates.py` discovers Python-backed skills only from `src/easy_cheese/skills/*/commands.py`. Its `_RETIRED_REDIRECT_SKILLS` set still names `ultracook`; with the directory gone, the entry matches no file.[^5]

[^1]: `.claude-plugin/plugin.json`; `tests/python/test_ultracook_skills.py` `TestUltracookStubRemoved`
[^2]: `skills/cheese/SKILL.md:202`; `skills/cheese/SKILL.md:216`; `tests/python/test_cheese_contracts.py` `test_ultracook_redirect_forwards_the_hard_flag`
[^3]: `.github/skill-budgets.json`; `.github/scripts/validate_skills.py:47` (`TARGET_TOKENS`); `tests/fanout/python/test_fanout_engine.py` `TestReferencesPresent`
[^4]: `src/easy_cheese/shared/paths.py:45`; `src/easy_cheese/skills/age/coder_spawn.py:47`; `skills/cook/references/manifest-schema.json:3`
[^5]: `scripts/runtime_gates.py:246`; `scripts/runtime_gates.py:286`

_Source: removal of the stub on branch `chore/remove-ultracook-stub` · Updated: 2026-12-27 · Supersedes: the redirect-stub description from the deployment reference correction for [PR #729](https://github.com/paulnsorensen/easy-cheese/pull/729)._
