# Skill Python bundle doctrine

Every Python-backed skill ships one same-named `.pyz` archive.
Wedge builds the archive; it adds no runtime launcher, sidecar lock, or first-run download.
Runtime source stays under `src/` and `packages/easy-cheese-review/src/`; skill archives are generated deployment files.
`main` tracks no archive. CI commits them only to `dist`, the default branch.[^1]

## Skill deployment contract

- A Python skill ships exactly `skills/<skill>/scripts/<skill>.pyz`.
- A skill without Python ships no Python archive.
- Skill prose invokes only its own archive, never loose source, repository automation, `common.pyz`, or another skill's archive.
- Hand-written Python never lives under `skills/`.
- Build configuration lives in each skill's `wedge.toml`, over shared `skills/wedge.toml`.
- Installed skill trees need the archive, not the build configuration.
- Markdown, templates, and other non-executable skill resources remain ordinary files.
- Wedge is a build dependency only. Archive startup needs Python, not pip, uv, or network access.[^2]

## Source and package layout

Runtime Python has two import roots under `src/`, plus one package under `packages/`:

```text
src/
├── easy_cheese/
│   ├── shared/
│   ├── cli/
│   └── skills/
│       └── <python_skill_name>/
└── easy_cheese_schemas/
```

`easy_cheese_schemas` is an independently published distribution.
Wedge copies selected local runtime packages directly; this build does not create internal application or shared-runtime wheels.[^3]

`easy-cheese-review` is a second distribution with its own project directory. It builds its own wheel. `publish-pypi.yml` publishes it in a job that waits for the schemas job, because the review package can require a schemas version that only that job uploads:

```text
packages/easy-cheese-review/
├── pyproject.toml          # its own wheel; depends on easy-cheese-schemas>=4.0.1,<5
└── src/easy_cheese_review/ # rubric, ast-grep rule pack (package data), facts
```

The package also ships the review rules that `/age` shares with other reviewers.
`skills/age/references/` holds the only copy, because an installed skill must work without the Python package.
The sdist build takes the files from there through `force-include`, and the wheel build starts from the sdist.
Two other designs fail: Wedge refuses a source tree with a symbolic link, and a committed second copy can drift.
Each merge to `main` that changes a shipped file gets its own release, so a consumer can install the rules that `/age` uses.
`scripts/review_package_release.py` compares the sdist of `main` with the latest sdist on PyPI, and publishes the next patch version when they differ.
The version in `pyproject.toml` is a floor: raise it for a minor or major release only. The patch number on PyPI can be higher.
The earlier design needed a version edit for each rule change, and a test compared the files with a recorded digest. It still missed an edit that merged after its version was released.
The job installs `easy-cheese-schemas` from PyPI for its import check. A review change that cannot import with the released schemas therefore stops the job until the schemas are released.
A daily run repeats the comparison, so a failed run delays a release by one day at most, if its cause is gone.
The package is built in a job without the PyPI token, and a second job with the token only uploads the files. The build runs each day, so a bad release of a build tool must not reach the token.
Both packages are built with the hash-locked tools of `requirements/build.txt` and with `--no-isolation`, because an isolated build downloads the newest hatchling. The tests that build a package use the same file, so they need no network.
The schemas job runs its suite while it holds the PyPI token, so `requirements/test.txt` locks pytest and PyYAML too.

A separate project directory lets the package build its own wheel and sdist without a second `pyproject.toml` at the repository root.
The package may import only `easy_cheese_schemas`, never `easy_cheese`.
`skills/age/wedge.toml` lists it in `include`, so only the `/age` archive carries it.
A skill-level `include` replaces the shared one, so that list repeats the schemas.
`src/easy_cheese/skills/age/commands.py` keeps the `severity` leaves literal (`_SEVERITY_LEAVES`) and imports its targets lazily, so repository scripts that import the manifest from `src/` alone still work.[^11]

Skill slugs use kebab-case. Python package segments use underscores.
Skill-owned code lives in `src/easy_cheese/skills/<python_skill_name>/`.
Shared code lives in `src/easy_cheese/shared/`.
The `cli/` package owns command surfaces and reply presentation.
Tests stay under `tests/`; repository build and maintenance programs may live under `scripts/`.[^3]

## Per-skill runtime contents

Each archive contains:

1. its own skill package and immutable resources;
2. `easy_cheese.shared`, `easy_cheese.cli`, and required package initializers;
3. `easy_cheese_schemas`;
4. `easy_cheese_review`, only in an archive whose `wedge.toml` includes it (today, `/age`);
5. the pure-Python dependencies pinned by `uv.lock`.

Each manifest's `source_paths` selects local files beneath `src/easy_cheese` without flattening package paths.
The `/age` manifest also includes the review package from `packages/easy-cheese-review/src/`.
It explicitly includes initializers, shared support, CLI support, and its own skill.
It does not include other skill packages or infer an import closure.[^4]

The root project's schema dependencies and `runtime` dependency group define the third-party closure.
`requirements/runtime.txt` pins the same closure for tests; a repository test detects drift.[^5]

## Zip-safe runtime

Archives may contain Python modules, bytecode, immutable package resources, and distribution metadata.
Dependencies must be platform-independent, pure Python, and zip-importable.

The following remain prohibited:

- native extensions and platform-specific libraries;
- required external executables as bundled dependencies;
- runtime package installation or archive downloads;
- caller-managed extraction before execution.

An archive runs from the ZIP. Startup extracts nothing and writes no runtime cache, so it needs no writable directory.[^2]
Read package data through `importlib.resources`. A path built from `__file__` points inside the ZIP, where file-system calls find nothing.
`resources.as_file` copies a directory only from Python 3.12, so `/age` copies its ast-grep rules to a temporary directory itself.
Thus `age review-evidence` needs a writable temporary directory.
An install can overwrite an archive in place while a process runs it, and later reads from the ZIP then fail.
A long-running command such as `mold review serve` reads its package data when it starts.
The `archive_python` fixture in `tests/conftest.py` runs an archive on Python 3.11 and 3.15; use it for a command that reads package data.

## Build enforcement

`just wedge-build` runs the pinned `wedge bundle` command.
It writes executable archives directly into their skill directories, where Git ignores them.
`just test` and the CI test job build the archives before any suite executes one.
A test fails when `main` tracks an archive.[^6]

Wedge exports the locked dependency closure, verifies wheel hashes, and builds reproducible archives.
The content comparison ignores compressor differences.
Selected source files and complete schema resources feed the build.
No easy-cheese custom ZIP writer, import-closure walker, or runtime loader is required.[^4]

`scripts/runtime_gates.py` checks generated sources, command surfaces, and skill-owned archive references.
Tests execute the archives that the same run built.
They inspect archive membership and run staged archives without repository imports.
The release workflow builds the archives from the tagged commit, then stages them.[^7]

## Publication to dist

The `publish dist` workflow runs on every push to `main`, on an hourly schedule, and on manual dispatch, one run at a time.
Each run builds the archives from the `main` tip, so a lost or cancelled run loses nothing; the next run catches `dist` up.
It stages and validates the shipped tree and runs each archive. The validate workflow runs the same checks on every pull request.
`scripts/publish_dist.py` then writes one commit: the full `main` tree plus the built archives, with a `Source-Commit` trailer.
One fast-forward push moves `dist`, so an install never mixes a new `SKILL.md` with an old archive.
The publisher refuses a source off `main` or one that diverges from the last published source.
A source behind the last published one is a no-op (`superseded`), and a `dist` tip without a `Source-Commit` trailer is published over with a warning (PR #811).
Scheduled and dispatched runs use the workflow file on `dist` (the default branch) but check out and publish `main`.

`dist` is the default branch, so `npx skills add`, `gh skill install`, scheduled workflows, and Dependabot read it.
It holds the full tree so those readers still find workflows, manifests, and source.
Pull requests branch from and target `main`; a workflow moves pull requests opened against `dist` to `main`.
Because no pull request carries an archive, archive merge conflicts cannot occur.[^10]

## Command discovery and generated sources

Each skill declares its public surface in an immutable `COMMANDS` tuple.
Handlers use `@bundle_command`; `derive_command` produces the command records.
Dispatch imports the selected target lazily and passes command-local arguments.
Command targets return integer process statuses.[^8]

The runtime gate derives the skill roster from `src/easy_cheese/skills/*/commands.py`.
A test compares that roster with the skill manifests.
`just update-generated` repairs generated runtime modules.
`scripts/render_generated_regions.py` generates command inventories and schema-backed prose.
Edit generator inputs instead of generated regions.[^7]

## Decision and migration boundary

PR #729 replaces the repository's custom builder with Wedge, not its self-contained deployment model.
The approved A correction kept archives in the main repository so branch and commit installs remain complete.
It rejects the proposed extensionless launchers, sidecar locks, rolling release assets, and first-run downloads.[^9]

PR #807 moves the committed archives from `main` to `dist`, with user approval.
Committed archives on `main` made every pull request that touched shared source conflict on every archive.
Installs from the default branch and from `dist` commit SHAs stay complete, so the A correction's install guarantee holds.[^10]

Option B would keep archives only in versioned release trees.
[Issue #732](https://github.com/paulnsorensen/easy-cheese/issues/732) assesses B; it does not authorize migration.

The old private-wheelhouse builder remains retired.
The [Pyz bundling pipeline](./pyz-bundling-pipeline.md) records the current build and release flow.

[^1]: AGENTS.md; skills/*/wedge.toml
[^2]: skills/*/scripts/*.pyz; tools/wedge/uv.lock; AGENTS.md
[^3]: pyproject.toml; src/easy_cheese/; src/easy_cheese_schemas/
[^4]: skills/wedge.toml; skills/*/wedge.toml; tools/wedge/pyproject.toml
[^5]: pyproject.toml; uv.lock; requirements/runtime.txt; tests/python/test_wedge_pin.py
[^6]: justfile:`wedge-build`, `test`; .gitignore; .github/workflows/validate.yml; tests/python/test_publish_dist.py
[^7]: scripts/runtime_gates.py; tests/conftest.py; scripts/stage_release.py; tests/python/test_stage_release.py
[^8]: src/easy_cheese/shared/bundle_commands.py; src/easy_cheese/skills/*/commands.py
[^9]: https://github.com/paulnsorensen/easy-cheese/pull/729; https://github.com/paulnsorensen/easy-cheese/issues/732
[^10]: https://github.com/paulnsorensen/easy-cheese/pull/807; .github/workflows/publish-dist.yml; scripts/publish_dist.py; .github/workflows/retarget-dist-prs.yml
[^11]: packages/easy-cheese-review/pyproject.toml; skills/age/wedge.toml; src/easy_cheese/skills/age/commands.py

_Source: user-approved A correction to PR #729, the dist move in PR #807, and the Wedge ZIP runtime · Updated: 2026-12-28 · Supersedes: launcher-and-lock deployment, whole-runtime vendoring, temporary test archives, and Shiv cache extraction; the custom builder remains retired._
