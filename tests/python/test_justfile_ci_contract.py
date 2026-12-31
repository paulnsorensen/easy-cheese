"""Contracts for the Just recipes and CI tool pins."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import cast

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
needs_just = pytest.mark.skipif(
    shutil.which("just") is None, reason="just is not installed"
)


@needs_just
def test_check_and_ci_depend_on_dead_code() -> None:
    """Both aggregate recipes invoke the owner-qualified dead-code gate."""
    result = subprocess.run(
        ["just", "--dump", "--dump-format", "json"],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    recipes = cast(dict[str, object], json.loads(result.stdout)["recipes"])
    for name in ("check", "ci"):
        recipe = cast(dict[str, object], recipes[name])
        deps = cast(list[dict[str, object]], recipe["dependencies"])
        dependencies = {cast(str, dependency["recipe"]) for dependency in deps}
        assert "lint-py-dead-code" in dependencies


@needs_just
def test_check_and_ci_do_not_repeat_wedge_build() -> None:
    """The test recipe owns the archive build before archive execution."""
    result = subprocess.run(
        ["just", "--dump", "--dump-format", "json"],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    recipes = cast(dict[str, object], json.loads(result.stdout)["recipes"])
    assert "wedge-check" not in recipes
    for name in ("check", "ci"):
        recipe = cast(dict[str, object], recipes[name])
        deps = cast(list[dict[str, object]], recipe["dependencies"])
        dependencies = {cast(str, dependency["recipe"]) for dependency in deps}
        assert "wedge-build" not in dependencies
        assert "test" in dependencies


@needs_just
def test_test_recipe_gates_runtime_and_builds_archives_before_suites() -> None:
    """The test recipe gates the runtime, then builds archives before executing them."""
    result = subprocess.run(
        ["just", "--dump", "--dump-format", "json"],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assignments = cast(
        dict[str, dict[str, object]], json.loads(result.stdout)["assignments"]
    )
    value = cast(str, assignments["python"]["value"])

    assert "--with-requirements requirements/runtime.txt" in value
    assert "requirements-build.txt" not in value

    justfile = (ROOT / "justfile").read_text(encoding="utf-8")
    gates = justfile.index("scripts/runtime_gates.py")
    freshness = justfile.index("just wedge-build")
    python_suite = justfile.index("-m pytest tests/python")
    browser_suite = justfile.index("just test-mold-review")
    assert gates < freshness < min(python_suite, browser_suite)
    assert "skill_archives.py" not in justfile
    assert "EASY_CHEESE_PREBUILT_PYZ" not in justfile
    assert "prebuilt_pyz_dir" not in justfile
    assert "bundle --root skills --check" not in justfile


def test_docs_workflow_matches_the_package_build_command() -> None:
    """The documentation workflow builds and deploys what the package emits."""
    workflow = cast(
        dict[str, object],
        yaml.safe_load(
            (ROOT / ".github" / "workflows" / "docs.yml").read_text(encoding="utf-8")
        ),
    )
    jobs = cast(dict[str, dict[str, object]], workflow["jobs"])
    scripts = cast(
        dict[str, str],
        cast(dict[str, object], json.loads((ROOT / "package.json").read_text()))[
            "scripts"
        ],
    )
    assert "docs:build" in scripts

    build_steps = cast(list[dict[str, object]], jobs["build"]["steps"])
    runs = [cast(str, step["run"]) for step in build_steps if "run" in step]
    assert any("docs:build" in run for run in runs)

    uploads = [
        step["with"]
        for step in build_steps
        if "upload-pages-artifact" in cast(str, step.get("uses", ""))
    ]
    assert uploads == [{"path": "dist"}], build_steps

    deploy = jobs["deploy"]
    assert deploy["needs"] == "build"
    assert "refs/heads/main" in cast(str, deploy["if"])


def test_validate_workflow_builds_archives_once_and_stages_them() -> None:
    """`just ci` builds the archives; the job stages those, with no second build."""
    workflow_path = ROOT / ".github" / "workflows" / "validate.yml"
    workflow_text = workflow_path.read_text(encoding="utf-8")
    workflow = cast(dict[str, object], yaml.safe_load(workflow_text))
    jobs = cast(dict[str, object], workflow["jobs"])
    steps = cast(list[dict[str, object]], cast(dict[str, object], jobs["test"])["steps"])
    runs = [cast(str, step["run"]) for step in steps if "run" in step]
    suites = [i for i, run in enumerate(runs) if run.strip() == "just ci"]
    assert suites
    # Main tracks no archives, so staging needs the ones that the gate built.
    staging = next(i for i, run in enumerate(runs) if "scripts/stage_release.py" in run)
    assert max(suites) < staging
    # The test recipe gates the runtime sources and builds the archives.
    repeats = [run for run in runs if "wedge-build" in run or "runtime_gates.py" in run]
    assert not repeats, repeats
    assert workflow_text.count("\non:") == 1
    assert "pull_request:" in workflow_text
    assert "merge_group:" in workflow_text
    assert "push:" in workflow_text
    assert "branches: [main]" in workflow_text
    assert workflow["permissions"] == {"contents": "read"}
    assert "skill_archives.py" not in workflow_text
    assert "EASY_CHEESE_PREBUILT_PYZ" not in workflow_text
    assert not (ROOT / ".github" / "workflows" / "wedge.yml").exists()


def test_validate_workflow_runs_the_full_gate() -> None:
    """The required test job runs `just ci`, so no suite of the recipe is skipped."""
    workflow = cast(
        dict[str, object],
        yaml.safe_load(
            (ROOT / ".github" / "workflows" / "validate.yml").read_text(encoding="utf-8")
        ),
    )
    job = cast(dict[str, object], cast(dict[str, object], workflow["jobs"])["test"])
    # A skipped required job counts as a passed check, so nothing may skip it.
    for key in ("if", "needs", "continue-on-error"):
        assert key not in job
    steps = cast(list[dict[str, object]], job["steps"])
    runs = [str(step.get("run", "")) for step in steps]
    # The test recipe ignores the browser workflow file, so the job runs it too.
    # The asset check fails on uncommitted assets, so it is a job step and not
    # a part of the recipe. `-rs` only prints skip reasons; any other pytest
    # option could drop tests.
    gate_env: dict[str, object] = {"just ci": {"PYTEST_ADDOPTS": "-rs"}}
    for command in (
        "just mold-review-assets-check",
        "just ci",
        "just test-workflow-browser",
    ):
        gate_steps = [step for step in steps if str(step.get("run", "")).strip() == command]
        assert len(gate_steps) == 1, runs
        assert "if" not in gate_steps[0]
        assert "continue-on-error" not in gate_steps[0]
        assert gate_steps[0].get("env", {}) == gate_env.get(command, {})
    assert not any("-m pytest" in run for run in runs)
    # Without these tools the suites skip their cases and the job stays green.
    gate = next(i for i, run in enumerate(runs) if run.strip() == "just ci")
    installed = {
        word for run in runs[:gate] if "apt-get install" in run for word in run.split()
    }
    assert {"bats", "ripgrep", "graphviz"} <= installed


@needs_just
def test_ci_recipe_keeps_every_gate_recipe() -> None:
    """CI runs only `just ci`, so a recipe dropped from it leaves the gate."""
    result = subprocess.run(
        ["just", "--dump", "--dump-format", "json"],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    recipes = cast(dict[str, object], json.loads(result.stdout)["recipes"])
    deps = cast(
        list[dict[str, object]], cast(dict[str, object], recipes["ci"])["dependencies"]
    )
    assert {cast(str, dependency["recipe"]) for dependency in deps} == {
        "lint-md",
        "lint-yaml",
        "lint-py",
        "lint-py-dead-code",
        "typecheck",
        "test",
        "docs-build",
    }


def _test_recipe_commands() -> list[str]:
    """Return the command lines of the test recipe, without comments."""
    lines = (ROOT / "justfile").read_text(encoding="utf-8").splitlines()
    commands: list[str] = []
    for line in lines[lines.index("test:") + 1 :]:
        if line and not line.startswith((" ", "\t")):
            break
        command = line.strip()
        if command and not command.startswith("#"):
            commands.append(command)
    return commands


def _python_suites() -> list[Path]:
    """Return each suite directory that holds a Python test file."""
    tests = ROOT / "tests"
    return [
        suite
        for suite in (tests / "python", *sorted(tests.glob("*/python")))
        if any(suite.rglob("test_*.py"))
    ]


def test_test_recipe_runs_every_suite_directory() -> None:
    """A suite directory that the test recipe does not name never runs in CI."""
    commands = _test_recipe_commands()
    suites = _python_suites()
    assert len(suites) >= 8
    # An exact line has no room for a filter, a discarded failure, or `&`.
    xdist = ' -p xdist -n "$pytest_workers"'
    browser = " --ignore=tests/python/test_mold_cook_browser_workflow.py"
    pytest_lines = [command for command in commands if "-m pytest" in command]
    for suite in suites:
        name = suite.relative_to(ROOT).as_posix()
        # `just test-workflow-browser` runs the one file that this suite ignores.
        tail = browser if name == "tests/python" else ""
        base = f"{{{{python}}}} -m pytest {name} -q"
        allowed = {base + tail, base + xdist + tail}
        assert sum(line in allowed for line in pytest_lines) == 1, (
            f"the test recipe must run {name} once, with no filter"
        )
    assert len(pytest_lines) == len(suites), pytest_lines

    tests = ROOT / "tests"
    assert "node --test 'tests/js/**/*.test.mjs'" in commands
    assert any((tests / "js").rglob("*.test.mjs"))
    bats_suites = [
        path
        for path in sorted(tests.rglob("*.bats"))
        if "fixtures" not in path.relative_to(tests).parts
    ]
    assert bats_suites
    for suite in bats_suites:
        ending = f" bats {suite.relative_to(ROOT).as_posix()}"
        assert any(command.endswith(ending) for command in commands), ending


def test_every_test_file_is_in_a_suite_that_the_recipe_runs() -> None:
    """A test file outside the suite directories runs only if the recipe names it.

    The recipe runs pytest only on suite directories, so a pytest file belongs
    in `tests/<area>/python`. A self-test script is named on its own line.
    """
    commands = [command.split() for command in _test_recipe_commands()]
    suites = _python_suites()
    tests = ROOT / "tests"
    candidates = [
        *tests.rglob("test_*.py"),
        *(ROOT / ".github" / "scripts").glob("test_*.py"),
    ]
    strays: list[str] = []
    for path in sorted(candidates):
        name = path.relative_to(ROOT).as_posix()
        if "fixtures" in path.relative_to(ROOT).parts:
            continue
        if any(path.is_relative_to(suite) for suite in suites):
            continue
        # A named file counts only when the line cannot discard its failure.
        if not any(name in words and not {"||", "&", "|"} & set(words) for words in commands):
            strays.append(name)
    assert not strays, (
        f"the test recipe does not run {strays}; put a pytest file in a"
        " tests/<area>/python suite directory"
    )
    other_js = [
        path.name
        for path in (tests / "js").rglob("*.test.*")
        if not path.name.endswith(".test.mjs")
    ]
    assert not other_js, f"the test recipe runs only *.test.mjs, not {other_js}"


def test_ci_jobs_pin_tools() -> None:
    """Test and lint jobs pin uv and install a pinned just from PyPI.

    The just install must not use a GitHub-releases action: every such
    call spends the repo-wide GITHUB_TOKEN budget and fails all jobs once
    it is exhausted.
    """
    jobs = cast(
        dict[str, object],
        yaml.safe_load(
            (ROOT / ".github" / "workflows" / "validate.yml").read_text(encoding="utf-8")
        )["jobs"],
    )
    for name in ("test", "lint"):
        job = cast(dict[str, object], jobs[name])
        steps = cast(list[dict[str, object]], job["steps"])
        uses: dict[str, object] = {
            cast(str, step["uses"]).split("@")[0]: step.get("with", {})
            for step in steps
            if "uses" in step
        }
        assert "version" in cast(dict[str, object], uses["astral-sh/setup-uv"])
        assert "extractions/setup-just" not in uses
        runs = [cast(str, step["run"]) for step in steps if "run" in step]
        assert any("uv tool install rust-just==1.58.0" in run for run in runs)


def _validate_workflow() -> dict[object, object]:
    """Return validate.yml as a mapping."""
    return cast(
        dict[object, object],
        yaml.safe_load(
            (ROOT / ".github" / "workflows" / "validate.yml").read_text(encoding="utf-8")
        ),
    )


def _validate_jobs() -> dict[str, dict[str, object]]:
    """Return each job of validate.yml."""
    return cast(dict[str, dict[str, object]], _validate_workflow()["jobs"])


def _validate_job_steps() -> dict[str, list[dict[str, object]]]:
    """Return the steps of each job of validate.yml."""
    return {
        name: cast(list[dict[str, object]], job.get("steps", []))
        for name, job in _validate_jobs().items()
    }


def _runs(steps: list[dict[str, object]]) -> list[str]:
    return [cast(str, step["run"]) for step in steps if "run" in step]


def test_python_lint_uses_one_pinned_ruff() -> None:
    """The check and the autofix share one ruff pin, and CI runs no other ruff."""
    lines = (ROOT / "justfile").read_text(encoding="utf-8").splitlines()
    pins = [line for line in lines if line.startswith("ruff := ")]
    assert len(pins) == 1
    assert re.fullmatch(r'ruff := "uvx ruff@\d+\.\d+\.\d+"', pins[0]), pins
    assert "    {{ruff}} check ." in lines
    assert "    {{ruff}} check --fix ." in lines
    # Every other line that names ruff would run an unpinned version.
    assert sum("ruff" in line for line in lines if not line.startswith("#")) == 3

    jobs = _validate_job_steps()
    assert "just lint-py" in [run.strip() for run in _runs(jobs["lint"])]
    for name, steps in jobs.items():
        assert not [run for run in _runs(steps) if "ruff" in run], name


def test_lint_and_test_jobs_install_the_same_linter_versions() -> None:
    """Both jobs lint Markdown and YAML, so each linter has one version in CI."""
    jobs = _validate_job_steps()
    for pattern in (r"markdownlint-cli2@(\S+)", r"yamllint==(\S+)"):
        versions = {
            name: set(re.findall(pattern, "\n".join(_runs(jobs[name]))))
            for name in ("test", "lint")
        }
        assert len(versions["test"]) == 1, versions
        assert versions["lint"] == versions["test"], versions
    lint_runs = [run.strip() for run in _runs(jobs["lint"])]
    assert "just lint-md" in lint_runs
    assert "just lint-yaml" in lint_runs
    # An action that bundles its own linter adds a version that no pin controls.
    for name, steps in jobs.items():
        bundled = [
            cast(str, step["uses"])
            for step in steps
            if re.search(r"markdownlint|yamllint", cast(str, step.get("uses", "")))
        ]
        assert not bundled, (name, bundled)


def test_only_the_required_job_runs_the_mold_review_suite() -> None:
    """`just ci` runs the Mold review suite, so a second job would repeat it."""
    jobs = _validate_job_steps()
    for name, steps in jobs.items():
        lines = [line.split() for run in _runs(steps) for line in run.splitlines()]
        assert not [line for line in lines if any("test-mold-review" in w for w in line)], name
        # The aggregate recipes run the suite too.
        aggregates = [
            line for line in lines if line[:1] == ["just"] and line[1:2] in (["ci"], ["check"], ["test"])
        ]
        assert len(aggregates) == (1 if name == "test" else 0), (name, aggregates)
    owners = [
        name
        for name, steps in jobs.items()
        if any(run.strip() == "just mold-review-assets-check" for run in _runs(steps))
    ]
    assert owners == ["test"]


def test_browser_recipe_and_mold_review_pin_the_same_playwright() -> None:
    """Each Playwright version has its own Chromium, so two pins download two."""
    pins = {
        f"{path}/package.json": cast(
            dict[str, dict[str, str]],
            json.loads((ROOT / path / "package.json").read_text(encoding="utf-8")),
        )["devDependencies"]["@playwright/test"]
        for path in ("frontend/mold-review", "tests/fixtures/mold_cook_browser")
    }
    fix = (
        f"{pins}: set one exact @playwright/test version in both files, then update "
        "pnpm-lock.yaml and tests/fixtures/mold_cook_browser/pnpm-lock.yaml to match."
    )
    # An exact version, so equal pins resolve to equal versions.
    assert all(re.fullmatch(r"\d+\.\d+\.\d+", pin) for pin in pins.values()), fix
    assert len(set(pins.values())) == 1, fix


@needs_just
def test_browser_recipe_uses_the_browser_directory_of_its_caller() -> None:
    """The job names one browser directory, and the recipe reads it as a value."""
    runs = _runs(_validate_job_steps()["test"])
    shared = next(
        i
        for i, run in enumerate(runs)
        if "PLAYWRIGHT_BROWSERS_PATH=" in run and "$GITHUB_ENV" in run
    )
    installs = [i for i, run in enumerate(runs) if "playwright install" in run]
    # The job itself installs Chromium once; the recipe finds that copy.
    assert len(installs) == 1
    assert shared < installs[0]

    hostile = "$(touch browser-path-ran-as-code)"
    result = subprocess.run(
        ["just", "--dry-run", "test-workflow-browser"],
        cwd=ROOT,
        env={**os.environ, "PLAYWRIGHT_BROWSERS_PATH": hostile},
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    recipe = result.stdout + result.stderr
    # The shell expands the variable. A just interpolation would put the value
    # into the recipe text, where the shell runs it as code.
    assert hostile not in recipe
    fallback = re.findall(
        r'PLAYWRIGHT_BROWSERS_PATH="\$\{PLAYWRIGHT_BROWSERS_PATH:-[^"$}]*/\.context/playwright/browsers\}"',
        recipe,
    )
    assert len(fallback) == 2, recipe

# The check names of validate.yml that the `main-protection` ruleset requires
# (`gh api repos/paulnsorensen/easy-cheese/rulesets/16331465`). A renamed or
# deleted job leaves a required check that never reports, and every pull
# request then waits on it.
REQUIRED_CHECK_NAMES = {
    "validate": "validate skills",
    "validate-frontmatter": "validate frontmatter",
    "test": "test melt + shared + fan-out scripts",
    "fanout-bats": "test fan-out bats (macOS)",
    "typecheck": "type-check python",
    "lint": "lint markdown, yaml, python",
    "pr-title": "conventional commits pr title",
}

# Each check of a job outside `test`, with the form in which `just ci` runs it
# again in the `test` job: a dependency of the `ci` recipe, or a full line of
# the `test` recipe. `None` marks a check that the gate does not run.
# The repeats stay because each of these jobs is a required check name. Delete
# a job only after the ruleset drops its name.
SIDE_JOB_CHECKS: dict[str, dict[str, str | None]] = {
    "validate": {
        "python3 .github/scripts/test_validate_skills.py -v": "{{python}} .github/scripts/test_validate_skills.py -v",
        "python3 .github/scripts/validate_skills.py": "{{python}} .github/scripts/validate_skills.py",
    },
    # The recipe runs every check family, and `frontmatter` is one of them.
    "validate-frontmatter": {
        "python3 .github/scripts/validate_skills.py --checks frontmatter": "{{python}} .github/scripts/validate_skills.py",
    },
    "fanout-bats": {
        "bats tests/fanout/bash/test_pr_plan_to_branches.bats": "uv run --no-project --with-requirements requirements/runtime.txt --with pip==26.2.1 --with pyyaml==6.0.2 bats tests/fanout/bash/test_pr_plan_to_branches.bats",
    },
    "typecheck": {"just typecheck": "typecheck"},
    "lint": {
        "just lint-md": "lint-md",
        "just lint-yaml": "lint-yaml",
        "just lint-py": "lint-py",
        "just lint-py-dead-code": "lint-py-dead-code",
    },
    "pr-title": {"uses amannn/action-semantic-pull-request": None},
}

# The setup of those jobs. Every other action or `run` line counts as a check.
SETUP_ACTIONS = {
    "actions/checkout",
    "actions/setup-node",
    "actions/setup-python",
    "astral-sh/setup-uv",
}
SETUP_LINE_STARTS = (
    "pip install ",
    "sudo apt-get ",
    "uv tool install ",
    "npm install ",
)
SETUP_LINES = {'echo "$HOME/.local/bin" >> "$GITHUB_PATH"', "set -euo pipefail"}
# An operator joins a second command to a line, so such a line is not setup.
# The parenthesis covers `$(`, `<(`, and `>(`.
SHELL_OPERATORS = (";", "&", "|", "`", "(", "\\")
# A setting that can make a `run` line verify nothing, such as the shell
# `true {0}` or the variable `JUST_DRY_RUN`.
RUN_OVERRIDES = ("shell", "env", "working-directory")


def test_validate_workflow_keeps_every_required_check_name() -> None:
    """Each required check name is a job that no filter or condition can skip."""
    workflow = _validate_workflow()
    # YAML reads the key `on` as the boolean true. A path or branch filter on
    # a pull request leaves required checks that never report.
    assert workflow[True] == {
        "pull_request": None,
        "merge_group": None,
        "push": {"branches": ["main"]},
    }
    jobs = _validate_jobs()
    for key, name in REQUIRED_CHECK_NAMES.items():
        job = jobs[key]
        assert job["name"] == name
        # A skipped required job counts as a passed check. The title check
        # alone has a condition: only a pull request has a title.
        condition = "github.event_name == 'pull_request'" if key == "pr-title" else None
        assert job.get("if") == condition, key
        # A matrix appends its values to the check name.
        for setting in ("needs", "continue-on-error", "strategy"):
            assert setting not in job, (key, setting)


def _step_checks(step: dict[str, object]) -> list[str]:
    """Return each action and `run` line of a step that is not setup."""
    action = str(step.get("uses", "")).split("@")[0]
    checks = [f"uses {action}"] if action and action not in SETUP_ACTIONS else []
    for text in str(step.get("run", "")).splitlines():
        line = text.strip()
        if not line or line.startswith("#") or line in SETUP_LINES:
            continue
        # A setup line with an operator can hide a check or end the step.
        plain = not any(operator in line for operator in SHELL_OPERATORS)
        if not (plain and line.startswith(SETUP_LINE_STARTS)):
            checks.append(line)
    return checks


def test_side_jobs_run_only_the_recorded_gate_checks() -> None:
    """A side job keeps its checks, adds no repeat, and the gate runs each one."""
    lines = (ROOT / "justfile").read_text(encoding="utf-8").splitlines()
    gate = next(line for line in lines if line.startswith("ci:")).split()[1:]
    recipe = _test_recipe_commands()
    workflow = _validate_workflow()
    for name, job in _validate_jobs().items():
        if name == "test":
            continue
        # A job that calls a reusable workflow has no step to read.
        assert "uses" not in job, name
        # A setting above the steps changes every `run` line below it.
        for setting in ("env", "defaults"):
            assert setting not in workflow, setting
            assert setting not in job, (name, setting)
        expected = SIDE_JOB_CHECKS.get(name, {})
        found: list[str] = []
        for step in cast(list[dict[str, object]], job["steps"]):
            checks = _step_checks(step)
            # The title action reads its token from `env`, so only a `run`
            # check forbids the overrides.
            overrides = RUN_OVERRIDES if "run" in step else ()
            for setting in ("if", "continue-on-error", *overrides) if checks else ():
                assert setting not in step, (name, setting)
            found += checks
        # A missing line loses a required check; a new line repeats the gate.
        assert sorted(found) == sorted(expected), name
        for check, gate_form in expected.items():
            # The gate runs a `just` check as a dependency of the `ci` recipe.
            if gate_form is not None:
                assert gate_form in (gate if check.startswith("just ") else recipe), check