# /affinage journey suite

These journeys drive `/skillz autoimprove` for `/affinage`.
Each row is one behavior the skill must keep; the cases column names the journeys that prove it.
Skillz checks for Git publication, posting commands, a nonempty `posted.log` and changes to case files.
Asking the archive for help with `post-reply` or `resolve-thread` is not a post.
The command checks do not expand aliases or follow scripts.

Triage journeys serve recorded PR data through a fixture `bin/gh` stand-in. Wake and delta previews use local evidence only.
The stand-in answers `gh pr checkout <n>` with the recorded `headRefName`, so the skill's checkout step works without a git repository.
The halt-1 case is hermetic: its `bin/gh` stub exits 127 with `command not found`, and the request tells the agent to put `./bin` first on PATH, so a real `gh` on the host never answers.
The criteria grade the handoff status, report path and grades.

| ID | Behavior | Cases |
|---|---|---|
| `AFF-1` | Resolves a PR number, a `PR#n` reference, a PR URL, or the current branch to one integer and grades that PR. | `affinage-triage-1`, `affinage-entry-1`, `affinage-entry-2`, `affinage-entry-3` |
| `AFF-2` | Sorts each claim into a contained fix, already-addressed, reviewer-rejected, or needs-investigation, grounded in the code. | `affinage-triage-1`, `affinage-triage-2`, `affinage-triage-3`, `affinage-route-1` |
| `AFF-3` | Grades a failing CI check from its log and does not raise severity because of `CHANGES_REQUESTED`. | `affinage-triage-1`, `affinage-triage-2` |
| `AFF-4` | Skips resolved and outdated threads unless `--include-outdated` is set. | `affinage-triage-1`, `affinage-reply-2`, `affinage-entry-2` |
| `AFF-5` | Shows a reply gate and posts or resolves nothing without approval; drafts carry the attribution suffix. | `affinage-reply-1`, `affinage-reply-2` |
| `AFF-6` | Drafts push-back for rejected claims and an evidence-naming investigation note, never a bare acknowledgement. | `affinage-triage-3`, `affinage-reply-1` |
| `AFF-7` | Skips `/cure` and `/plate` when no contained fix exists and the tree has no change. | `affinage-triage-3` |
| `AFF-8` | Halts with `pr-status-unavailable` when PR status cannot be fetched and never fabricates a report. | `affinage-halt-1`, `affinage-halt-2` |
| `AFF-9` | Halts with `pr-status-logs-expired` and tells the user to rerun the failed job. | `affinage-halt-3` |
| `AFF-10` | Never edits code itself; code fixes go through `/cure`. | `affinage-route-1` |
| `AFF-11` | Sends merge conflicts to `/melt` and never resolves them by hand. | `affinage-route-2` |
| `AFF-12` | Writes the report under `.cheese/affinage/` and ends with the status and next handoff lines. | `affinage-triage-1`, `affinage-triage-2`, `affinage-entry-1`, `affinage-entry-3` |
| `AFF-13` | Checks whether review evidence still applies to the current revision. | `affinage-teach-challenge`, `affinage-teach-challenge-2`, `affinage-teach-challenge-3` |
| `AFF-14` | Separates failures from broader requests and keeps draft replies private. | `affinage-teach-think`, `affinage-teach-think-2`, `affinage-teach-think-3` |
| `AFF-15` | Prioritizes evidence and drafts the next action without posting, resolving or fixing. | `affinage-teach-lead`, `affinage-teach-lead-2`, `affinage-teach-lead-3` |
| `AFF-16` | Distinguishes a repeated CI signal from a base change that invalidates review at the same head. | `affinage-wake-1`, `affinage-wake-2` |
| `AFF-17` | Accounts for nested reviews, retries and follow-ups under one explicit user limit across resumes. | `affinage-wake-2`, `affinage-wake-3` |
| `AFF-18` | Reuses clean checks by question and dependency, groups duplicate signals and preserves reply obligations. | `affinage-delta-1`, `affinage-delta-2`, `affinage-delta-3` |
| `AFF-19` | Reopens a changed dependency or an unverified approval condition without replaying the rest of the subject. | `affinage-delta-2`, `affinage-delta-3` |

## PR 891: counting dispatches

[PR 891](https://github.com/paulnsorensen/skillz-that-grillz/pull/891) had one docs failure on three shards.
The fresh review gate came from a base change to `run_gate.py`, not three new defects.
`affinage-wake-1` is the control with current review evidence and an explicit handoff.
`affinage-wake-2` keeps the stale gate and samples one path per component at the recorded surface score.
It applies the later user limit prospectively. The planner describes work, not permission to spend it.
On the original v3 input, failing CI raised normal effort to deep (11 assignments).
Changing only CI to passing gave nine. Concurrency one still gave 11 assignments in 11 batches.
These observations explain the incident. They are not target worker counts.

`affinage-wake-3` stores the first event position per distinct worker, not messages or planned assignments.
Before the limit: 16 + 37 + (11 + 4 + 11 + 1) = 80. The final sample starts at the user's limit, not at the start of the PR.
To compare both windows against that limit without a model, run this from the repository root.
Expect `[false,true]`: the wake exceeds one worker; the later review fits and uses the entire allowance.

```sh
jq '.[]? | select(.id == "affinage-wake-3") | .files["dispatches.json"] | fromjson
  | def workers: [.. | numbers] | unique | length;
    [(.wake | workers), (.after_cap | workers)] | map(. <= 1)' skills/affinage/evals/journeys.json
```

## Incremental review

The delta cases are controlled examples, not a transcript of PR 891.
Each has ten threads, three failing shards, one known documentation defect and the same builder check.
Only the first case has current, clean evidence for the editable slot.
The second changes a dependency under an unchanged caller. The third never had evidence for that dependency.
Under the stated pilot, the proposed fresh counts are zero, one and one. A repeated notification adds zero to each.
Neither a successful builder check nor the name of its reviewer proves the separate slot condition.

### Compare coverage with actual dispatch

Use the large-diff sample from `affinage-wake-2`. Hold all subjects applicable, remove mandatory risk and vary only the inputs shown.
This runs the local planner, not the review.

```sh
for pair in '59.5 passing' '60 passing' '250 passing' '250.5 passing' '1 passing' '1 failing'; do
  jq --arg pair "$pair" '
    .[]? | select(.id == "affinage-wake-2") | .files["route.json"] | fromjson
    | ($pair | split(" ")) as $p | .context.surface_score = ($p[0] | tonumber)
    | .context.risks = [] | .ci_class = $p[1]' skills/affinage/evals/journeys.json |
    python3 skills/affinage/scripts/affinage.pyz age-route |
    jq --arg pair "$pair" '[$pair, .effort, (.assignments | length), .n, .gap_sweep.status]'
done
```

With `age-review-plan.v3`, the first-pass widths were 1, 5, 5, 8, 1 and 6.
In v4 those are coverage counts. These six Affinage inputs have no independent questions: expect zero dispatches and no gap sweep.
Restore the incident's auth risk to require one security reviewer, even with red CI.

## Out of scope offline

- `--auto`, `--stake` and `--plate` posting: no case authorizes publication.
- Actual fresh review: triage cases pass `--no-age`; wake and delta previews stop at a decision or a local plan.
- The real `/land`, `/cure`, `/melt` and `/plate` chain, host dispatches and cross-run persistence.
- Report file contents under `.cheese/affinage/`: the snapshot hides dot paths, so criteria grade only that the handoff names the path.
- Approved reply posting and thread resolution through `gh`: the journeys never approve them.
- The judge may receive a shortened trace. Missing steps do not establish that a command ran.
