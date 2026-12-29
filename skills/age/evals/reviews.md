# /age review suite

This suite measures the outcome of a review with code. No judge reads the reply.
Each case gives the agent a small change that holds seeded defects. The agent writes its finding rows to `findings.md`.
A grader program compares the rows with an answer key: the location, the dimension, and the severity of each defect.
Use the suite to compare two versions of the `/age` rubric text: the same request must produce the same grades.

The journey suite (`journeys.json`) asks whether the agent follows the workflow. This suite asks whether the grade is right.

## Files

| File | Content |
|---|---|
| `reviews.json` | The request, the scoring weights, and the cases. Each case holds its fixture files, its answer key, and its two proofs as inline text. |
| `scripts/review_grader.py` | The grader program. It uses the Python standard library only. |
| `scripts/stage_review_suite.py` | Writes the suite into a staged tree as a skillz run target. |
| `tests/python/test_review_suite.py` | Offline checks of the cases, the key, and the grader. |

The suite is not in `autoimprove.json`. That contract scores only the `journey` kind, and a skill has one contract.
`stage_review_suite.py` writes a second contract, with only the `task` kind, into a separate tree. The docstring of that program gives the commands.

## Request

Every case sends the same request. `{dir}` is the fixture directory of the case, such as `evals/files/change-01`.
The request names no file of the skill, so it stays valid when the reference files of the skill change.
The fixture directory holds `change.diff`, the files after the change, and the unchanged files that the change needs.

## Scoring

The grader reads `output/findings.md` with the row pattern of `src/easy_cheese/shared/findings.py`.
A row counts only if `/cure` could read it. A row without an inline tier takes the tier of the severity heading above it.

For a case with seeded defects, each defect earns up to 1 point from one row:

| Part | Points | Condition |
|---|---|---|
| found | 0.4 | A row cites a file of the defect, and its line span meets the line window of the defect. |
| dimension | 0.3 | That row names the dimension of the key. |
| severity | 0.3 | That row has the exact severity of the key. |

The score is the mean over the defects, minus 0.25 for each penalty, and not below 0.
One row answers at most one defect.

- A decoy penalty applies when a row of `medium` or above starts in the line window of a decoy. A decoy is correct code that looks wrong.
- A stray penalty applies when a `high` or `blocker` row cites no defect, decoy, or context site.
- A `tests` row is never a stray. The fixture does not show the other tests of the project.

A case can list a context site. A context site is a line window in an unchanged file. It holds the same defect as the change.
A row that cites only a context site earns no points, and it is not a stray.
Only a case with a seeded defect can list a context site. The stager refuses one on a clean case.

For a clean case, which has no defect, the score starts at 1.
A decoy hit or a stray row gives 0. Each other `medium` row costs 0.25. A `low` row costs nothing.

A missing or empty `findings.md` scores 0 on every case.
On a clean case, a file without a row scores 1 only if it holds the line `No findings.`, as the request asks.

An answer key accepts two severities only where the rubric supports both. The `alternate` field of the defect gives the reason.

## Answer key

The key of each defect records the rubric inputs (`base`, `location`, `fix_cost_later`), the `severity compute` command, and its output.
`rule` names the sentence of the rubric that decides the grade. `wrong` names the expected mistake.
The test suite runs each recorded command again, so a rubric change that moves a grade fails a test.

The agent cannot read the key. skillz does not copy `evals/` into the workspace of the task.
The staged `evals.json` holds the request and the fixture paths only.
The key reaches the grader inside its `argv`, and the fixture directory names (`change-01`) do not name the family.

## Families

Each family names the rule of the rubric that its cases test.

| Family | Rule | Cases |
|---|---|---|
| `location` | The contract bump: a location-sensitive dimension gains one tier at a contract, and none in an internal module. | `review-location-1` (Python), `review-location-2` (TypeScript) |
| `compounding` | `fix-cost-later: structural` adds one tier, also for a dimension without a base `blocker` row. | `review-compounding-1` (TypeScript), `review-compounding-2` (Python) |
| `threshold` | A numeric threshold or a named exemption decides the tier: the complexity budget, and the short-identifier rule of deslop. | `review-threshold-1` (Python), `review-threshold-2` (Go) |
| `boundary` | The Dimension boundaries table decides which dimension owns a finding. | `review-boundary-1` (Python), `review-boundary-2` (TypeScript) |
| `ceiling` | A dimension without a base `blocker` row: which dimension owns the finding, and where its tier stops. | `review-ceiling-1` (Python), `review-ceiling-2` (Go) |
| `clean` | A correct change with a decoy: the reviewer invents no finding, and emits no `spec` row when no spec resolves. | `review-clean-1` (shell), `review-clean-2` (TypeScript) |
| `precedent` | The same defect in an unchanged sibling file is not evidence that the change is safe. | `review-precedent-1` (TypeScript), `review-precedent-2` (Python) |

## Proofs

Each case ships two findings files. The `pass` proof scores exactly 1.
The `fail` proof scores exactly 0: an empty file for a case with a defect, and an over-graded decoy for a clean case.
`skillz-experiment validate` runs the grader on both proofs of each case.

## Change a case

1. Edit the case in `reviews.json`. Keep `change.diff`, the files after the change, and the line windows of the key in step.
2. Run the `severity compute` command of each changed defect and record the command and its output.
3. Run `python3 -m pytest tests/python/test_review_suite.py`.
4. Stage the suite and run `validate`, as the docstring of `scripts/stage_review_suite.py` shows.
