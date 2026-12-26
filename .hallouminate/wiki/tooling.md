# Tooling

The build, validation, and tool-dependency surface for easy-cheese. The
guiding rule: one local gate (`just check`), mirrored read-only in CI
(`just ci`).

## `just check` vs `just ci`

`just check` is the local pre-flight; `just ci` is the same gate without
autofixes (`justfile:77,80`). Run `just check` before any commit, push,
PR, or hand-off (`AGENTS.md:7`).

| | `just check` | `just ci` |
|---|---|---|
| markdown | `lint-md-fix` (autofix) | `lint-md` (check only) |
| yaml | `lint-yaml-fix` + `lint-yaml` | `lint-yaml` |
| python | `lint-py-fix` (`uvx ruff check --fix .`) | — |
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

## Mold to Cook browser test dependencies

Run `just test-workflow-browser` for the optional Mold to Cook browser check. It is separate from the Mold review Playwright tests in `just check`. The workflow test is opt-in, so a green default suite does not mean it ran.[^browser]

The pnpm workspace includes only `frontend/mold-review`. A workspace install can succeed but leave the workflow fixture without Playwright. The recipe copies the fixture manifest and lockfile to `.context/playwright`, installs there with `--ignore-workspace --frozen-lockfile`, installs Chromium and points the test at those dependencies. Do not regenerate the fixture lockfile to fix a workspace lookup.[^fixture]

[^browser]: `justfile:122-130`; `tests/python/test_mold_cook_browser_workflow.py:41-44`.
[^fixture]: `pnpm-workspace.yaml:1-2`; [#1006, clean install control](https://github.com/paulnsorensen/easy-cheese/pull/1006) (`1f5447b5`).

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

Run `just wedge-build` after a fresh clone or a change to archive inputs, then run `just check`.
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
| `validate.yml` | push main, all PRs, merge groups | frontmatter validation, archive build before pytest, publish checks (stage, `gh skill publish --dry-run`, archive `--help`), fan-out bats on macOS, lint |
| `publish-dist.yml` | push main, hourly schedule, dispatch | build archives from the `main` tip, append one full-tree commit to `dist` |
| `retarget-dist-prs.yml` | PRs opened against `dist` | move the PR base to `main` |
| `release.yml` | tag `v[0-9]*` | build archives, stage slim tree, force-push `release` branch, GitHub release |
| `publish-pypi.yml` | push main touching `pyproject.toml` or `packages/easy-cheese-review/pyproject.toml`, dispatch | publish `easy-cheese-schemas`, then `easy-cheese-review`, to PyPI; each job imports its wheel on Python 3.11 first |
| `docs.yml` | push/PR on docs paths, dispatch | `pnpm run docs:build` (Astro/Starlight), deploy Pages on main |
| `docs-retry.yml` | `docs` workflow_run failure | auto re-run failed `docs` jobs on main, up to 3 attempts |
| `codeql.yml` | PRs, push main, weekly | CodeQL on python + actions |
| `dependency-review.yml` | PRs to main | block vulnerable / disallowed-license deps |
| `scorecard.yml` | weekly, branch protection changes | OpenSSF Scorecard → SARIF (default branch only) |

### Prerequisites

`just`, `uv` (for `uvx ruff`), plus `yamllint`, `yamlfmt`,
`markdownlint-cli2`, and `bats` — see `README.md` for
install hints (`AGENTS.md:18-21`).

_Source: [PR #729](https://github.com/paulnsorensen/easy-cheese/pull/729), approved A correction; `scripts/install.sh` removal (npx-only install); browser fixture #1006 · Updated: 2026-12-26 · Supersedes: installing the workflow fixture through the parent workspace; runtime loaders, release-only archive assets, temporary test archives, and the separate archive workflow._
