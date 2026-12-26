# Contribute to easy-cheese

Thank you for your interest. We welcome contributions of all sizes. A typo fix is as useful as a feature.
This document explains how to prepare and submit a change.

## File an issue

- Search [open issues](https://github.com/paulnsorensen/easy-cheese/issues) before you open a new issue.
- Use the bug report template or the feature request template.
- Do not open a public issue for a security vulnerability. Read [`SECURITY.md`](./SECURITY.md).

## Local setup

Install these prerequisites before you run the checks:

- Python 3.12 or later, for the Python suites and the documentation generator.
- `just` and `uv`, which resolve every Python tool for each recipe.
- bats-core and ShellCheck, for the Bash suites.
- yamllint, yamlfmt, and markdownlint-cli2, for the format checks.
- Node.js 22 or later with Corepack, for the JavaScript suite and the documentation build.

```sh
git clone https://github.com/paulnsorensen/easy-cheese.git
cd easy-cheese
brew install just uv bats-core yamllint yamlfmt markdownlint-cli2 node
corepack enable
just check
```

`just check` uses `uv` to resolve the Python tools temporarily. It builds every skill archive before any archive executes.

## Build skill archives

Each Python skill ships one executable archive at `skills/<skill>/scripts/<skill>.pyz`.
Wedge builds self-contained archives at build time. It is not a runtime dependency.
Users run the archive directly with Python; no loader or first-run download exists.

The `main` branch tracks no archives; Git ignores them.
On every merge to `main`, the `publish dist` workflow builds them and appends one commit to `dist`, the default branch.
That commit holds the full `main` tree plus the archives, so pull requests never conflict on an archive.
Branch from `main` and open pull requests against `main`. A branch cut from `dist` carries archives and fails CI.

Run `just wedge-build` after a fresh clone, and after changing runtime source under `src/`, `pyproject.toml`, `uv.lock`, a phase contract, or a `wedge.toml`.

```sh
just wedge-build
```

`just wedge-build` builds each skill through the pinned Wedge and rewrites its archive.
The archive closure comes from `uv.lock`: the schemas' dependencies plus the `runtime` dependency group in `pyproject.toml`.
`requirements/runtime.txt` pins the same closure for the test and typing environments; a test keeps the two equal.
To bump `fromargs`, update the `runtime` group in `pyproject.toml`, run `uv lock`, update `requirements/runtime.txt` and `requirements/typing.txt`, then run `just wedge-build`.
To bump Wedge, change the commit in `tools/wedge/pyproject.toml`, run `uv lock --project tools/wedge`, then run `just wedge-build`.

Each Python skill declares its public subcommands in `commands.py`.
Declare each handler with the `@bundle_command("<name>")` decorator at its definition site.
The decorator records the command name on the function. It does not create a mutable registry.
Compile each decorated handler into a command with `derive_command(handler, "<summary>")`.
Collect the results in an immutable `COMMANDS` tuple.
`validate_command_surface` rejects a declared name that `COMMANDS` omits.
It also rejects a `COMMANDS` entry that no decorator declares.
Make each handler accept `list[str]`.
Build the command surface with `fromargs.App` and return `build_app().run(argv)`.
A `fromargs` handler returns data; `fromargs` prints it as one JSON document on stdout.
Raise `fromargs.CliError` for a refusal; `fromargs` writes one JSON line, `{"error", "exit_code"}`, to stderr.
Write diagnostics to stderr. Return an integer process status.
Do not modify `sys.argv`. Do not run the target through `runpy`.
See `src/easy_cheese/skills/affinage/commands.py` for a complete manifest.

Do not commit a `.pyz` archive. `just test` builds the archives before the suites run, and a test fails when `main` tracks one.

## Documentation style

Follow the repository guidance for project terms and the established cheese flavor.
For other editorial decisions, follow the [Google developer documentation style guide](https://developers.google.com/style/).
Write directly to the reader. Use active voice and sentence case for headings.
Format code names with backticks. Use descriptive link text.
Edit root documents such as `README.md` and `CONTRIBUTING.md`. The documentation build generates copies under `website/content/docs/`.

## Run tests

```sh
# Run every suite: skill validators, Python, JavaScript, and Bash.
just test

# Run the full gate: format, lint, types, tests, documentation, and archives.
just check
```

Run `just check` before you open a pull request.

### Run the gate in an isolated checkout

From the source repository root on Linux or macOS, use this command instead of making a temporary copy by hand:

```sh
PYTEST_WORKERS=2 python3 scripts/verify_isolated.py
```

The command runs `just check` on the committed `HEAD` of the current checkout.
It does not include uncommitted edits or ignored local configuration.
It installs the pinned frontend dependencies in the temporary checkout.
Install the normal check tools and Playwright Chromium in advance.
With the frontend dependencies present in your source checkout, run `corepack pnpm --dir frontend/mold-review exec playwright install chromium` to populate the normal browser cache.

The command uses the normal tool caches without copying them into scratch.
If you set `TMPDIR`, use a directory outside any Git checkout so repository discovery tests stay isolated.
It removes only its own temporary directory when the check finishes, whether it passes or fails.
It returns the check's exit code and prints the path to the retained log.
Each run keeps `check.log` and any Mold Playwright reports and test results under `.cheese/verification/run.*` in the source checkout.

Ctrl-C or SIGTERM sent to the launcher requests a stop after the active step finishes.
The launcher waits before removing scratch, then returns 130 or 143.
If a step is killed directly by a signal, the launcher leaves scratch rather than risk deleting files in use.
SIGKILL or a crash can also leave scratch.
This command does not clean up temporary directories from other commands.

## Evals

A skill with a journey suite keeps it under `skills/<skill>/evals/`.
A journey case gives the skill one task and lists the criteria that grade the result.
A gate checks the tool trace and, for some skills, the output files.
When the gate fails, the judge model does not grade the journey.

- To learn what the gates check, read the [journey eval gates page](https://github.com/paulnsorensen/easy-cheese/blob/main/.hallouminate/wiki/architecture/journey-eval-gates.md).
- `python3 scripts/journey_gate_compiler.py` writes the gate program into `skills/<skill>/evals/autoimprove.json`, and a test fails when the program differs from its sources.
  To change a gate, edit `scripts/journey_gates/<skill>.py` or `scripts/journey_gates/common.py`, then run the compiler.

The journey tests in `just test` run offline and call no model.

## Submit a pull request

1. Fork the repository and create a topic branch from `main`.
2. Make your change. Keep each commit focused on one concern. This structure helps reviewers.
3. Use [Conventional Commits](https://www.conventionalcommits.org) for the pull request title.
   Examples include `feat: add X`, `fix: handle Y`, and `docs: explain Z`.
   The squash merge uses the pull request title as the commit subject.
4. Complete the pull request template. Explain why the change is necessary.
5. Wait for CI to pass. Address the review comments.

### Merge a pull request

The [Mergify](https://mergify.com) merge queue merges every pull request into `main`.
Do not use the merge button.
When the pull request is approved and CI is green, comment `@mergifyio queue` on it.
The queue merges `main` into the pull request, runs the required checks again, and squash-merges it.
The queue merges one pull request at a time, so `main` receives only trees that CI tested.
To remove a pull request from the queue, comment `@mergifyio dequeue`.
The queue rules are in [`.mergify.yml`](./.mergify.yml).

## Code of Conduct

The [Contributor Covenant](./CODE_OF_CONDUCT.md) governs participation in this project.
You agree to follow it when you contribute.

## License

Your contribution uses the same license terms as the project. Read [`LICENSE`](./LICENSE).
