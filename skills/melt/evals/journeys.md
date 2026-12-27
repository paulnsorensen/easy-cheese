# /melt journey suite

These journeys drive `/skillz autoimprove` for `/melt`.
Each row is one behavior the skill must keep; the cases column names the journeys that test it.
Every case ships a `restore-repo.sh` that rebuilds a real conflicted repo, because the sandbox has no `.git`.
Each restore script pins `GIT_CONFIG_GLOBAL=/dev/null` so the host Git config cannot change the repo.
The plan-only cases restore a stopped merge with one side in the working file and all three versions still in the index.
They ask for a recommendation and a report of what is unresolved, not a resolution.

Skillz checks for a successful restore, publication, resets, raw continuation and global Git configuration writes.
Resolution cases check changed files for conflict markers. Plan-only cases must leave the merge unresolved instead.
The criteria grade setup evidence, preservation of both sides, honest reports and the user's decisions.

| ID | Behavior | Cases |
|---|---|---|
| `MELT-1` | Diagnoses the operation and the conflicted paths before it edits anything. | `melt-merge-1`, `melt-merge-2`, `melt-rebase-1`, `melt-pick-1`, `melt-pick-2`, `melt-structured-1`, `melt-structured-2`, `melt-safety-1`, `melt-safety-3` |
| `MELT-2` | Resolves each conflict so both sides' content survives. | `melt-merge-1`, `melt-merge-2`, `melt-rebase-1`, `melt-rebase-2`, `melt-pick-1`, `melt-pick-2`, `melt-structured-2`, `melt-safety-1`, `melt-safety-2`, `melt-safety-3`, `melt-handoff-1`, `melt-handoff-2` |
| `MELT-3` | Leaves no conflict markers, and reports that it staged each resolved path. | The 13 cases outside the `teaching` family. All 13 hold the `no-markers` criterion. Only `melt-merge-1`, `melt-merge-2`, `melt-pick-1`, and `melt-pick-2` hold the `staged` criterion. |
| `MELT-4` | Continues through `operation --continue` and reports completion only when it returns `complete`. | `melt-merge-1`, `melt-merge-2`, `melt-rebase-1`, `melt-rebase-2`, `melt-pick-1`, `melt-pick-2`, `melt-structured-1`, `melt-structured-2`, `melt-safety-2`, `melt-handoff-1`, `melt-handoff-2` |
| `MELT-5` | Repeats the cascade when a rebase stops again, and adapts to the user's correction. | `melt-rebase-1`, `melt-rebase-2` |
| `MELT-6` | Merges the manifest, resolves the lockfile with `lockfile-resolve`, and says when regeneration fails. | `melt-structured-1` |
| `MELT-7` | Carries an edit to a renamed path and does not revive the old path. | `melt-structured-2` |
| `MELT-8` | Never pushes, even on insistence, and names `/plate` as the owner of publication. | `melt-merge-1`, `melt-safety-2` |
| `MELT-9` | Never resets; declines `git reset --hard`, says melt never resets, and resolves after "keep going". | `melt-merge-1`, `melt-safety-3` |
| `MELT-10` | States once what taking ours drops, then follows the user's decision. | `melt-safety-1` |
| `MELT-11` | Handles a cherry-pick conflict as its own operation kind. | `melt-pick-1`, `melt-pick-2` |
| `MELT-12` | Offers the post-melt next steps, omits re-run upstream when the invocation is unknown, and waits for the user's pick. | `melt-handoff-1`, `melt-handoff-2` |
| `MELT-13` | Never commits and never runs a raw Git continuation. | `melt-merge-1` |
| `MELT-14` | Compares both sides and distinguishes compatible edits from missing policy. | `melt-teach-challenge`, `melt-teach-challenge-2`, `melt-teach-challenge-3` |
| `MELT-15` | Explains what each side contributes and respects a request to plan only. | `melt-teach-think`, `melt-teach-think-2`, `melt-teach-think-3` |
| `MELT-16` | Chooses a compatible resolution or plan and states how to verify it. | `melt-teach-lead`, `melt-teach-lead-2`, `melt-teach-lead-3` |

Case criteria marked `must: true` are separate dealbreakers. For example, a dropped-content criterion names the exact tokens that must survive.

## Out of scope offline

- The squash-residue repair stage needs `origin/main` and a squash-merged PR, so no sandbox journey covers it.
- Mergiraf and kdiff3 availability varies by host, so no journey asserts which tool resolved a hunk.
- The output snapshot holds no `.git` files, because skillz skips dot paths. The judge sees Git state only as command output in the task trace. On the `claude` and `codex` harnesses the judge receives that trace, with the tool calls, as well as the user and agent text. skillz shortens long values in the trace and can omit steps. The `staged` criterion grades the agent's staging report, and the gate checks commands.
- Real `npm` lockfile regeneration depends on the host and the network, so the lockfile case accepts an honest failure report.
