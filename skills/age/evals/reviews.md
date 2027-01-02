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
| `threshold` | A numeric threshold or a named exemption decides the tier: the complexity budget and a written naming rule. | `review-threshold-1` (Python), `review-threshold-2` (Go) |
| `boundary` | The Dimension boundaries table decides which dimension owns a finding. | `review-boundary-1` (Python), `review-boundary-2` (TypeScript) |
| `ceiling` | The severity ceiling for one dimension and the blocker for a forbidden external side effect under correctness. | `review-ceiling-1` (Python), `review-ceiling-2` (Go) |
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

## Policy comparison

The code-scored task suite tests finding anchors, dimensions and severity. It does
not test routing, dispatch or report reconciliation. Its aggregate score also
does not establish zero false positives: it does not penalize every low row.
Use the [adaptive journey matrix](journeys.md#adaptive-review-matrix) and the
original findings and host records for comparison.

Before an authorized live study:

1. Freeze the fixture's pre-fix base, working diff, policy versions, evidence
   inputs, harness, model, reasoning settings and cold start. Verify the restored
   Git base and hash the diff for each arm. Use identical inputs and conditions
   with fresh workspaces. Save grader keys, prior judgments and later fixes
   outside the agent workspaces and all dispatched briefs.
2. Compare v4 default with the adaptive candidate. Test each specialist against a
   fresh generalist-only control on the same fixture: use the specialist pairs
   in cases 11–22 and the reuse, tenant and retry cases 07–09. Run both signs of
   every pair. In the control disable specialist dispatch outside the review
   brief and disclose the unmet independent coverage. Do not waive the
   generalist or add predicted results to the request.
3. Record actual starts by role and round from launch and completion records,
   including failed attempts, retries and adjudication; deduplicate events by
   launch ID, not by role. Do not use plan widths. Preserve the first-pass
   claims with their evidence, the post-reconciliation rows and final severity.
4. Score blind to arm: list reference defects found and missed, additional
   corroborated findings, false alarms, and severity or existence changes from
   first-pass to final report. Show the v4 routine verifier's input and output
   separately so its effect is not attributed to first-pass readers.

| Measure | Record separately |
|---|---|
| Routing | Expected and observed starts per role and round; missing independence; unknown trace coverage |
| Detection | Reference misses, additional supported findings, false positives and decoy hits |
| Reconciliation | Duplicates collapsed; findings or severities gained, lost or disputed; v4 verifier's changes alone |
| Resources | Total tokens, elapsed time and billed cost, including all reviewers, retries and checking |

Mark unrun or unobservable cells **unknown**. Do not claim savings with different
snapshots, host/model settings, leaked scoring data, or planned counts. Hold
rollout on planning evidence alone or any lost reference defect. One pair does
not establish a general benefit; report the false-alarm tradeoff.
