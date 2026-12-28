# Agent Instructions for easy-cheese

This document is for LLMs, agents, and automation tools working in this repository.

## Tenets

The [easy-cheese manifesto](MANIFESTO.md) states the tenets and the promises we make to users. The wiki keeps the [rulings and their record](.hallouminate/wiki/easy-cheese-manifesto.md#rulings).
Read both before you change a workflow, the role of a skill, or a contract between skills.

## Local checks and CI

CI is the full gate. The required `validate` workflow runs `just ci` on every pull request: Markdown and YAML lint, the dead-code check, the type check, the test suites, and the docs build. The same workflow runs `ruff check` in its `lint` job and the browser workflow test in a second step of the `test` job. Do not run `just ci`, `just check`, or `just test` locally unless the user asks for the full gate.

Run only the local check that matches the change:

- **Prose only:** Review the diff and run `git diff --check`. Do not run tests or builds.
- **Code or mixed changes:** Run only the tests that cover the code you changed. If a test executes a skill archive and its inputs changed, run `just wedge-build` first. Type-check changed Python files with basedpyright. If no relevant test exists, say so. Do not run unrelated tests.
- **Configuration** (workflows, `justfile`, lint and tool settings, lockfiles, `wedge.toml`): Run the one recipe that the setting controls, such as `just wedge-build` or `just lint-yaml`. For a workflow change, run `just lint-yaml` and `tests/python/test_justfile_ci_contract.py`. Its own CI run is the full check.
- **Failed CI:** Read the log of the failed job. Run that one check locally, even for a prose-only change. Fix the cause and push. Do not run the rest of the gate.

For `/plate`, the quality gate is the local check above. Record its command and its result. A red local check blocks the commit. Green CI on the pull request is the only signal that a change can merge.

`just check` runs the checks of `just ci` and adds lint autofixes for Markdown, YAML, and Python (ruff). It stays available to a person who wants the full gate on their own machine.

### Prerequisites

- [`just`](https://github.com/casey/just) — recipe runner
- [`uv`](https://github.com/astral-sh/uv) — `lint-py-fix` invokes `uvx ruff` (no global ruff install needed)
- `yamllint`, `yamlfmt`, `markdownlint-cli2`, `bats` — see README for install hints

## Skills in this repo

This is a skills-only collection following the [Agent Skills spec](https://agentskills.io/specification). Every change either adds, edits, or supports a skill under `skills/<name>/`.

## Skill Python bundle doctrine

This is the target contract. Existing violations are migration work; do not expand
them while enforcement is implemented separately.

- A skill that executes Python ships exactly one executable archive at
  `skills/<skill>/scripts/<skill>.pyz`, built by Wedge from
  `skills/<skill>/wedge.toml` over the shared `skills/wedge.toml`; a skill
  with no Python ships no archive. Skill prose invokes only its own archive.
- Runtime Python lives under `src/` and under
  `packages/easy-cheese-review/src/`. Tests remain under `tests/`; repository
  build, release, generation, and maintenance programs may live under
  `scripts/`.
- Published schemas live in `src/easy_cheese_schemas/`. All other runtime
  code, except `easy-cheese-review`, lives under `src/easy_cheese/`, split between
  `skills/<python_skill_name>/`, `shared/`, and `cli/`. Skill slugs remain
  kebab-case; Python package segments use underscores.
- `easy-cheese-review` is a second distribution. It lives in
  `packages/easy-cheese-review/` with its own `pyproject.toml` and
  `src/easy_cheese_review/`, so it builds its own wheel. `publish-pypi.yml`
  publishes it after `easy-cheese-schemas`. It holds the `/age`
  severity rubric, the ast-grep rule pack as package data, and the review
  facts. It may import only `easy_cheese_schemas`. The `/age` archive includes
  it through `skills/age/wedge.toml`.
- `easy-cheese-review` also ships the review rules that `/age` shares with
  other reviewers: `grading.md`, `dimension-*.md`, and `deslop-*.md` in
  `skills/age/references/`. That directory holds the only copy; the package
  build reads it through `force-include`. Keep `/age` commands, tools, and
  output forms out of those files. After a merge to `main` that changes a
  shipped file, `publish-pypi.yml` publishes the next patch version by itself.
  Edit the version in `packages/easy-cheese-review/pyproject.toml` only for a
  minor or major release.
- `cli/` holds command surfaces only; it may import `shared/` and schemas.
  `shared/` code must not import `cli/`.
- Archives may contain Python modules, bytecode, and immutable package
  resources. Dependencies must be pure Python and zip-importable. Native
  extensions, platform-specific libraries, required external executables,
  runtime package installation, and caller-managed extraction are prohibited.
- Each archive contains its own skill package and immutable resources, the
  shared and CLI support it uses, published schemas, the `easy-cheese-review`
  package when its `wedge.toml` includes it, and the pure-Python
  dependency closure pinned by `uv.lock`. It dispatches only its own skill's
  `COMMANDS`. Runtime use performs no archive download, loader lookup, or
  sidecar-lock verification. Shiv's transparent cache extraction remains
  part of the archive runtime; caller-managed extraction is prohibited.
- Wedge is a build-time dependency only. `main` tracks no archive:
  `just wedge-build` writes them as ignored build output, and `just test`
  builds them before any suite executes one. Hand-written Python never lives
  under `skills/`; archive metadata remains in `wedge.toml`.
- `dist` is the default branch and the published tree. Each `publish dist`
  run (push to `main`, hourly schedule, or manual dispatch) builds the archives
  from the `main` tip and appends one commit that holds the full `main` tree
  plus those archives. `scripts/publish_dist.py` only fast-forwards `dist`. A
  source older than the last published one is a no-op (`superseded`). A source
  that diverges from it is refused. A `dist` tip without a `Source-Commit`
  trailer is published over with a warning. Branch from `main` and target
  `main`; never push to or branch from `dist`.

The durable rationale and migration boundary live in
[the skill Python bundle doctrine](.hallouminate/wiki/architecture/skill-python-bundle-doctrine.md).

### Workflow skills (the cheese pipeline)

| Skill | Purpose |
|---|---|
| `/cheese` | Unified entry — classifies input and routes to the right downstream skill |
| `/briesearch` | External research router (Context7, Tavily, gh, local code) |
| `/mold` | Iterative dialogue that saves validated parent specs and early curd mini-specs; starting Cook from a spec is the one approval gate |
| `/culture` | No-code thinking partner that records the session's ideas, decisions, and info to the durable knowledge lane |
| `/pasteurize` | Hard-bug diagnosis — feedback-loop-first investigation, regression test, minimal fix, then handoff to `/cook` |
| `/cook` | Single implementation orchestrator: TDD-disciplined single-coder execution or fresh-context fan-out of an approved curd block, then review, fixes, and an open PR |
| `/press` | Adversarial test hardening after `/cook` |
| `/age` | Seventeen-dimension code review producing a severity-grouped findings report |
| `/affinage` | Triages a PR's review comments and CI failures through the `/age` lens, routes fixes to `/cure`, posts replies |
| `/cure` | Applies selected `/age` findings as focused fixes |
| `/plate` | Final durable-artifact gate, safe commit transaction, and ordinary-or-stacked PR publication |
| `/hard-cheese` | Metacognitive vibecheck gate before sharing for review (standalone or via `--hard` propagation) |
| `/melt` | Resolves merge / rebase / cherry-pick conflicts via the structural-merge cascade |
| `/wheypoint` | Checkpoints a mid-task conversation into a durable handoff at `.cheese/notes/<slug>.md`, resumable via `/cheese --continue` |

### Source-code routing

Workflow skills call source-code backends directly according to the shared
[`code-intelligence-routing.md`](skills/cheese/references/code-intelligence-routing.md)
contract.

See `README.md` for the full workflow and the suggested skill ordering.

## Evals

Each journey suite keeps its cases (`journeys.json`), behavior table
(`journeys.md`), and contract (`autoimprove.json`) in `skills/<skill>/evals/`.
Chain suites also keep `chains.json` and `chains.md` there.

Limit offline behavior tests to the code a skill ships in `scripts/`.
Static checks can verify required wording. Only a live run shows whether an agent follows the instructions.
Never write fake transcripts.
Offline checks of case format and staging do not test skill behavior.

- Declare checks shared by every case in `autoimprove.json` under
  `kinds.journey.checks`. Put a case-specific `checks` list on that case.
  The chain stager substitutes the chain's ownership checks.
- Use a required criterion for a rule that needs judgment or must hold
  even when a check cannot decide. Skillz does not show unknown results
  to the judge. See [journey eval gates](.hallouminate/wiki/architecture/journey-eval-gates.md).
- Build the archives before running Skillz `validate` and `plan` offline.
  See `scripts/stage_chain_suite.py` for the release-tree procedure.

## Durable memory

This repo keeps a durable-knowledge wiki at `.hallouminate/wiki/`
(git-tracked, corpus `repo:easy-cheese:wiki`), separate from the
transient per-task scratch under `.cheese/` (gitignored). **Recommended
default:** after a change lands on `main` that altered durable
knowledge — architecture, protocols, conventions, or a "why this design
not that one" decision — query the wiki and update it. Routine fixes and
per-task output stay in `.cheese/`.

This is a recommended default, not a hard gate: updating the wiki
requires the [hallouminate](https://github.com/paulnsorensen/hallouminate)
MCP server. When it is unavailable, skip the update — do not hand-edit
the LanceDB-indexed tree. See `.hallouminate/wiki/wiki-conventions.md`
for the durable-vs-transient boundary and the authoring loop.

## Development notes

- Python validators in `.github/scripts/` allow only `pyyaml` and `pytest` as third-party deps — see `.github/instructions/python.instructions.md`.
- Shell scripts and bats tests follow the rules in `.github/instructions/shell.instructions.md`.
- Source-code work follows `skills/cheese/references/code-intelligence-routing.md`: route by question or edit shape, preserve search → fresh bounded read → stale-safe write sequencing, prefer semantic and anchored backends, and report precision loss when only weaker fallbacks exist. Optional integrations — hallouminate (repo-wiki grounding for `/mold` and `/age`) and milknado (mikado task-graph backend for `/cook`'s fan pathway) — are wired in as optional plugins per `skills/cheese/references/optional-plugins.md`: they degrade gracefully when absent and never block a skill run.
- SKILL.md files must pass `validate_skills.py` (YAML frontmatter validation).
- Conventional Commits format for all commits and PR titles (enforced by `validate.yml` for PRs).
- Merge through the Mergify queue (`@mergifyio queue`); see `.mergify.yml`.
- Cheese / Dune / Mad Max / LOTR / Princess Bride flavor is welcome in user-facing docs and `SKILL.md` files. Keep commit messages and YAML frontmatter neutral.
- Shared skill text names roles and model tiers (`cheap`, `default`, `powerful`), not models. Put instructions for one host or one model in that host's overlay, not in the shared text. See [manifesto section 8](MANIFESTO.md#8-work-with-the-tools-you-have).
- Before you build an eval, a grader, or an optimization mechanism here, use the shared libraries in `skillz-that-grillz`. See [manifesto section 10](MANIFESTO.md#10-make-every-step-earn-its-place).
- For every workflow step that you add or keep, say what it does for the user. For a costly or repeated step, also compare equivalent tasks with and without the step, or say that the benefit is not measured yet and measure it afterward. A planned comparison is not a measured benefit. See [manifesto section 10](MANIFESTO.md#10-make-every-step-earn-its-place).
