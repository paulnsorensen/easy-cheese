# Tooling

The build, validation, and tool-dependency surface for easy-cheese. The
guiding rule: one full gate (`just ci`), which CI runs on every pull
request.

## `just check` vs `just ci`

`just ci` is the full gate. The `validate` workflow runs it in the
required `test` job. `just check` is the same gate with lint autofixes,
for a person who wants it locally. Agents run only the focused local
check for a change (`AGENTS.md`, "Local checks and CI").

| | `just check` | `just ci` |
|---|---|---|
| markdown | `lint-md-fix` (autofix) | `lint-md` (check only) |
| yaml | `lint-yaml-fix` + `lint-yaml` | `lint-yaml` |
| python | `lint-py-fix` (`uvx ruff@<pin> check --fix .`) | `lint-py` (check only, same pin) |
| tests | `test` | `test` |
| docs | `docs-build` (`pnpm run docs:build` → Astro/Starlight) | `docs-build` |

The `test` recipe runs the skill + wiki validator self-tests and
validators (`test_validate_skills.py`, `test_validate_wiki.py`,
`validate_skills.py`, `validate_wiki.py`), the pytest suites
(`tests/python`, `tests/shared/python`, `tests/fanout/python`,
`tests/schemas/python`, `tests/review/python`, `tests/hard-cheese/python`,
`tests/pasteurize/python`, `tests/wheypoint/python`), the JS suite
(`node --test 'tests/js/**/*.test.mjs'`), and the fan-out bats suite
(`tests/fanout/bash/test_pr_plan_to_branches.bats`). The Mold review
Playwright tests run alongside the foreground suites (`justfile`, `test`).

The required job installs ripgrep and Graphviz, because some tests skip
when a tool is missing. A skip does not fail the job, so the job sets
`PYTEST_ADDOPTS=-rs` to print the reason for each skip in the log. The
`test` recipe ignores `tests/python/test_mold_cook_browser_workflow.py`.
The job runs it in a second step, `just test-workflow-browser`. The
fixture of that test pins `@playwright/test`. An old pin can lack
Chromium support for the Ubuntu release of the runner: 1.55.0 failed on
Ubuntu 26.04 (`.github/workflows/validate.yml`, job `test`).

The required job does each costly step one time:

- **Archives.** `just ci` gates the runtime sources and builds the skill
  archives. The publish checks (stage, `gh skill publish --dry-run`,
  archive `--help`) run after the gate and stage those archives. Do not
  add a `just wedge-build` step to the job.
- **Chromium.** The job sets `PLAYWRIGHT_BROWSERS_PATH` for all steps.
  `just test-workflow-browser` uses that directory when the variable is
  set, and `.context/playwright/browsers` when it is not. Its install
  downloads nothing while the fixture and `frontend/mold-review` pin the
  same `@playwright/test`.
  The `npm` entry of `.github/dependabot.yml` is set to move both pins
  in one pull request. It allows only `@playwright/test`, lists `/` and
  `/tests/fixtures/mold_cook_browser`, and groups them by dependency
  name (`group-by: dependency-name`). No Dependabot run had tested the
  grouping when the entry merged (2026-12-31). A pull request that
  changes one pin fails the pin test in
  `tests/python/test_justfile_ci_contract.py`. Dependabot cannot rebase
  a `group-by` pull request, and it lists the dependency one time for
  each directory in the commit metadata (dependabot-core issues 14780
  and 15892, both open on 2026-12-31). The fixture has its own
  `pnpm-workspace.yaml`. Without it, pnpm run from the fixture directory
  resolves the root workspace, changes the root lockfile, and leaves the
  fixture lockfile stale. A security update ignores `target-branch` and
  opens on `dist`.
- **Mold review suite.** Only `just ci` runs it. The job also runs
  `just mold-review-assets-check`, which is a job step and not a part of
  the `test` recipe, because it fails on uncommitted assets.

Tool versions have one source each. The `justfile` pins ruff for
`lint-py` and `lint-py-fix`. The `test` and `lint` jobs install the same
`markdownlint-cli2` and `yamllint` versions and call `just lint-md` and
`just lint-yaml`. An action that bundles its own linter adds a version
that no pin controls. `tests/python/test_justfile_ci_contract.py` fails
on a second build step, an unpinned ruff, or two linter versions.

The side jobs (`validate`, `typecheck`, `lint`) repeat checks that
`just ci` runs in the `test` job. Each of their names is a required check
of the `main-protection` ruleset, so a job stays until the ruleset drops
its name. A job that keeps its name and runs no check would be a required
check that verifies nothing. The repeats add no wait: each side job takes
less than a minute, and the `test` job takes 8 to 12 minutes. The same
contract test pins the required names and the checks of each side job. It
fails when a side job loses a check or gains one.

Two side jobs are gone (2026-12-31): `validate-frontmatter` and
`fanout-bats`. The first ran one check family of `validate_skills.py`,
and the `validate` job runs every family. The second ran the bats file
that the `test` recipe also runs; its check name said macOS, but the job
ran on Ubuntu. The ruleset dropped both names first, and the jobs were
deleted after that. In the other order, every pull request waits for a
required check that never reports. No CI job passes `--checks` to
`validate_skills.py` now. The option stays for a local run of one check
family, and `test_validate_skills.py` still tests it.

The [overlap analyzer retirement](./adr/skill-overlap-ratchet-005.md) removes
the Rust test leg. To look for repeated prose in local `skills/*/SKILL.md`
files, run `python3 scripts/skill_prose_report.py .` from the checkout root.
The report is advisory. Neither `just check` nor CI uses it to gate changes.

Note the markdownlint globs are `skills/**/*.md`, `.agents/**/*.md`, and
`*.md` (`justfile:52-58`) — files outside those globs (for example this
wiki under `.hallouminate/wiki/`) are not linted by the gate, so keep
their markdown clean by hand. `validate_wiki.py` does run over the wiki
in `just test`, but its checks are structural only — single leading H1,
kebab-case stem, index markers present, and index entries and files
resolving to each other in both directions. Frontmatter and lifecycle
checks are deliberately *not* there (a separate seam, issue #206), and
discovery is hardcoded to `.hallouminate/wiki/` rather than read from
`config.toml` corpus paths
([adr/hallouminate-wiring-stack-004](./adr/hallouminate-wiring-stack-004.md)).
So a wiki page can be committed with broken links, stale citations, or —
as PR #398 proved — literal merge-conflict markers, and still pass the
gate.

## Validators

`.github/scripts/validate_skills.py` enforces the skill contract on every
`skills/<name>/SKILL.md` (`.github/scripts/validate_skills.py`):

- Path must be exactly `skills/<name>/SKILL.md` — nested sub-skills
  rejected (line 43).
- YAML frontmatter present, parseable, and a mapping (lines 53-62).
- `name` required, kebab-case
  (`^[a-z0-9]([a-z0-9-]{0,62}[a-z0-9])?$`), and equal to the parent
  directory name (lines 69-82).
- `description` required, non-empty, ≤ 1024 chars — the Codex limit
  (lines 84-92).
- No keys outside the allow-list (`name`, `description`, `license`,
  `compatibility`, `metadata`, `allowed-tools`, `version`,
  `argument-hint`, `disable-model-invocation`, `user-invocable`, `model`,
  `context`, `agent`, `hooks`) (lines 18-33, 94-96).

`test_validate_skills.py` is the unittest suite covering those rules.



### Dead-code gate

`just lint-py-dead-code` runs Vulture 2.16 over `src`, `scripts`, `.github/scripts`, and `tests` with no broad decorator ignores or path excludes. Findings fail unless they are explicitly classified by exact owner-qualified identities (schema Enum members, attrs fields, autouse `pytest.fixture`, or the small stdlib callback override set) or carry a definition-site `# noqa: V103` annotation for generated validator methods. This recipe is wired into CI alongside the local `just check` gate.

## Source-code routing vs optional MCPs

- **The shared contract names backend shape.** Workflow skills link
  `skills/cheese/references/code-intelligence-routing.md` and call the selected
  backend directly. The retired code-intelligence wrapper skills previously
  carried this policy.
- **Backend choice is conditional.** LSP wins for type-grounded
  definitions/references/renames/code actions; `sg` wins for structural
  metavariable patterns and codemods; tilth wins for broad source
  search/read/edit context in one fresh repo scan.
- **Optional MCPs are separate.** Context7, Tavily, hallouminate, and milknado
  help workflow skills, but they do not change the source-code routing rule.
- **Plain shell fallbacks are weaker evidence.** Use blind
  `grep`/`cat`/`sed`/`patch` only when no semantic backend exists, bound the
  operation, and report the precision loss.
- **Workflow skills stay portable.** There is no repo-wide MCP requirement.

## `.pyz` archives

Each Python skill ships one executable `skills/<skill>/scripts/<skill>.pyz`.
`main` tracks no archive; `publish dist` commits them to `dist`, the default branch.
The archive contains its own skill code, shared support, CLI support, schemas, and pinned dependencies.
No launcher, sidecar lock, or first-run download is required.[^1]

`just wedge-build` runs the Wedge commit pinned in `tools/wedge/uv.lock`.
Each manifest's `source_paths` preserves package paths while excluding other skill packages.
The `runtime` group and schema dependencies define the third-party closure in `uv.lock`.[^2]

Run `just wedge-build` after a fresh clone or a change to archive inputs, then run the focused tests.
`just test` builds the archives before tests execute them.
Focused test commands do not build archives; run `just wedge-build` first.
The release workflow builds the archives before release staging copies them.[^3]

See the [bundle pipeline](./architecture/pyz-bundling-pipeline.md) and
[skill Python bundle doctrine](./architecture/skill-python-bundle-doctrine.md).

[^1]: AGENTS.md; .github/workflows/publish-dist.yml; scripts/publish_dist.py
[^2]: skills/wedge.toml; skills/*/wedge.toml; pyproject.toml; uv.lock; tools/wedge/uv.lock
[^3]: justfile; tests/conftest.py; scripts/stage_release.py; .github/workflows/validate.yml; CONTRIBUTING.md

## CI workflows

Under `.github/workflows/`:

| Workflow | Trigger | Does |
|---|---|---|
| `validate.yml` | push main, all PRs, merge groups | frontmatter validation, the Mold asset check, the full gate (`just ci`, which builds the archives), the opt-in browser workflow test, and the publish checks (stage, `gh skill publish --dry-run`, archive `--help`) in the `test` job; type check; lint |
| `publish-dist.yml` | push main, hourly schedule, dispatch | build archives from the `main` tip, append one full-tree commit to `dist` |
| `retarget-dist-prs.yml` | PRs opened against `dist` | move the PR base to `main` |
| `dependabot-automerge.yml` | PRs to `main` | enable GitHub auto-merge on a Dependabot patch or minor bump; other bumps stay with a human |
| `release.yml` | tag `v[0-9]*` | build archives, stage slim tree, force-push `release` branch, GitHub release |
| `publish-pypi.yml` | push main touching `pyproject.toml`, `packages/easy-cheese-review/`, or `skills/age/references/`, daily schedule, dispatch | from the `main` tip, publish `easy-cheese-schemas` when its version is new, then `easy-cheese-review` when a shipped file changed, to PyPI; each wheel is imported on Python 3.11 first; a job without the PyPI token builds `easy-cheese-review` |
| `docs.yml` | push/PR on docs paths, dispatch | `pnpm run docs:build` (Astro/Starlight), deploy Pages on main |
| `docs-retry.yml` | `docs` workflow_run failure | auto re-run failed `docs` jobs on main, up to 3 attempts |
| `codeql.yml` | PRs, push main, weekly | CodeQL on python + actions |
| `dependency-review.yml` | PRs to main | block vulnerable / disallowed-license deps |
| `scorecard.yml` | weekly, branch protection changes | OpenSSF Scorecard → SARIF (default branch only) |

### `pull_request_target` needs the repository Actions policy

A `pull_request_target` workflow in this repository runs only if its
path is listed in the repository Actions policy 42636, "allow
pull_request_target for metadata-only workflows". A workflow that is not
listed ends with `startup_failure`, no jobs, and the misleading text
"This run likely failed because of a workflow file issue." The workflow
file is not the cause. Since 2026-12-02, GitHub blocks the event by
default in a public repository that has no Actions event policy to allow
it.[^4][^5]

Before you add a `pull_request_target` workflow, ask the repository
owner to add its path to the policy (Settings, Actions, Policies).[^6]
GitHub reads the workflow file from the default branch, which is `dist`
here, so an edit to the file has no effect until `publish dist` copies
it.[^5]

- **Paths listed (2026-12-31).**
  `.github/workflows/dependabot-automerge.yml` and
  `.github/workflows/retarget-dist-prs.yml`. The policy is `active`. Its
  one rule is `restrict_action_events` with
  `allowed_events: [pull_request_target]`.
- **Read the policy.**
  `gh api repos/paulnsorensen/easy-cheese/actions/policies/42636`.
  Drop the ID to list all policies.[^7]
- **Created.** 2026-12-28T09:39:02Z. It is the only policy that the
  repository lists.
- **Failure window.** 348 runs ended with `startup_failure`: 345 of
  `dependabot auto-merge` (2026-12-07T06:07:18Z to 2026-12-28T09:24:48Z)
  and 3 of `retarget dist prs` (2026-12-20 and 2026-12-22). No other
  workflow had a `startup_failure`. Runs that a person started failed
  too. The last good `pull_request_target` run before the window started
  at 2026-12-02T08:37:16Z, and no such run started between it and the
  first failure. The first good run after the policy started at
  2026-12-28T09:42:17Z. No run ended with `startup_failure` from then to
  2026-12-31.
- **Not verified.** `retarget-dist-prs.yml` has not run since
  2026-12-22. Only a new or reopened pull request against `dist` proves
  that it works again. The workflow runs on `opened` and `reopened`
  only, so a pull request that was opened against `dist` during the
  window stays on `dist` until a person moves it.

[^4]: https://github.blog/changelog/2026-11-02-pull_request_target-blocked-by-default-december-2
[^5]: https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target
[^6]: https://docs.github.com/en/actions/how-tos/administer/control-workflow-execution
[^7]: https://docs.github.com/en/rest/actions/policies

### Prerequisites

`just`, `uv` (for the pinned `uvx ruff`), plus `yamllint`, `yamlfmt`,
`markdownlint-cli2`, and `bats` — see `README.md` for
install hints (`AGENTS.md`, "Prerequisites").

_Source: [PR #729](https://github.com/paulnsorensen/easy-cheese/pull/729), approved A correction; `scripts/install.sh` removal (npx-only install) · Updated: 2026-10-18 · Supersedes: runtime loaders, release-only archive assets, temporary test archives, and the separate archive workflow._
