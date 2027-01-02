---
applyTo: ".github/scripts/**/*.py,tests/python/**/*.py"
---

# Python review checklist (CI validators + `tests/python` suite)

This checklist covers two of the Python surfaces of this repo. The runtime
code under `src/` and `packages/easy-cheese-review/src/`, the programs under
`scripts/`, and the other `tests/<area>/python` suites are outside it.

- `.github/scripts/` — CI validators (`validate_skills.py`, `validate_wiki.py`,
  and their `test_validate_*.py` self-tests). The `validate` jobs run
  `validate_skills.py` and its self-test on `python3` after a `pip install`
  of `pyyaml` and the hash-locked `requirements/runtime.txt`, because the
  validator imports `easy_cheese.shared.paths`. `just test` runs all four
  files through `uv run` with the same pins.
- `tests/python/` — pytest suite covering the runtime code of the skills
  (`src/easy_cheese/`), the schemas, the programs in `scripts/`, and the
  workflow and `justfile` contracts.
  Runs under `pytest` with stdlib-style fixtures via `conftest.py`.

## Hard rules

- **Dependencies are pinned.** `validate.yml` and the `justfile` pin `pyyaml`
  and `pytest`; `requirements/runtime.txt` hash-locks the runtime
  dependencies. The validators import only `pyyaml` from third parties. Tests
  import `pytest`, `pyyaml`, and the runtime dependencies of the code under
  test (`attrs`, `cattrs`, `fromargs`). Push
  back on PRs that pull in `requests`, `pydantic`, `pandas`, etc. — every
  new dep means a bootstrap step in CI and another supply-chain edge.
- **Python 3.12 baseline.** CI pins `python-version: "3.12"`. Don't reach
  for 3.13+ features without updating `validate.yml`, the `pythonVersion` in
  `pyproject.toml`, and `typecheck-install` in the `justfile` first; don't write
  3.8-compatible code "to be safe" either — the runner is fixed.
- **No filesystem writes from a validation run.** `.github/scripts/` files
  read and report; a validation run never mutates the tree. The one write is
  `validate_skills.py --write-budgets`, which regenerates
  `.github/skill-budgets.json` on request (`just update-skill-budgets`). A PR
  that adds autofix logic
  belongs in a separate skill or script, not in `validate_skills.py`.
- **Exit-code propagation is load-bearing.** Validators and pytest must
  exit non-zero on failure, or CI silently passes. `except Exception:`
  without re-raising or `sys.exit(1)` is a bug, not a style issue.

## What to flag

- New top-level functions over 40 lines — decompose.
- Bare `except:` or `except Exception:` that swallows errors in either
  surface. Validators must fail loud; tests must surface failures cleanly.
- Tests in `tests/python/*.py` or `test_validate_*.py` that don't
  actually assert on observable behavior — `assert True` after a
  `try/except` block is not a test.
- pytest tests that depend on filesystem state outside the tracked files
  of the repo and `tmp_path`, or on network access. Both make CI flaky.
- Hard-coded paths that escape the repo root (e.g. `/Users/...`,
  `os.path.expanduser("~/Dev/...")`). Use `Path(__file__).resolve()` or
  pytest's `tmp_path` / `monkeypatch.chdir`.

## What not to flag

- Missing type hints on internal helpers. Annotate function boundaries; let
  inference handle the rest.
- Missing docstrings on private functions with clear names.
- f-string vs `.format()` style preferences.
- Anything `ruff` or `basedpyright` would catch — CI runs both at pinned
  versions (`just lint-py`, `just typecheck`) and fails on their findings.
- pytest fixtures defined in `conftest.py` instead of inline. That's the
  conventional location and reviewers shouldn't relitigate it.
