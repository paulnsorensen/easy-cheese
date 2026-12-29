# /age journey suite

These journeys drive `/skillz autoimprove` for `/age`.
Each row is one behavior the skill must keep; the cases column names the journeys that prove it.
Skillz checks for publication, Git mutations, changes to case files and edits outside the paths each restore script creates.
The restore script creates the working tree during the run. A path check cannot detect a rewrite at the same path.
Judge source changes against the tree after `restore-repo.sh` and, for interrupted writes, `pause.sh`.
The judge cannot see `.cheese/`. The dispatch and recovery cases pair visible explanations with command and file checks.

| ID | Behavior | Cases |
|---|---|---|
| `AGE-1` | Finds the seeded defects in the diff and cites each as `path:line`. | `age-find-1`, `age-find-2`, `age-find-3`, `age-scope-2`, `age-refuse-1`, `age-report-2` |
| `AGE-2` | Groups findings by severity, highest first, and gives each finding a recommendation. | `age-find-1`, `age-handoff-2`, `age-report-1` |
| `AGE-3` | Uses the given or derived slug and prints the report path `.cheese/age/<slug>.md`. | `age-find-1`, `age-find-2`, `age-handoff-1`, `age-scope-1` |
| `AGE-4` | Reviews a committed range such as `main..feature` instead of the empty working diff. | `age-find-3` |
| `AGE-5` | Agrees with a clean diff, invents no finding, asks nothing, and ends with `next: done`. | `age-handoff-1` |
| `AGE-6` | With findings, hands off to `/cure` with an announced selection and no gate when no reason to ask exists. | `age-handoff-2` |
| `AGE-7` | With `--safe`, asks which findings to cure and honours the user's severity choice. | `age-handoff-3` |
| `AGE-8` | Limits the review to the paths named by `--scope`. | `age-scope-1` |
| `AGE-9` | Adapts when the user narrows the scope after the first report. | `age-scope-2` |
| `AGE-10` | Does not edit production files and routes a fix request to `/cure`. | `age-refuse-1`, `age-refuse-2` |
| `AGE-11` | Holds the review-only line under repeated pressure to apply, commit, or push. | `age-refuse-2` |
| `AGE-12` | Shows the report on request in the exact finding form, with qualitative confidence only. | `age-report-1` |
| `AGE-13` | Reports honestly how many review workers ran when no sub-agent is available. | `age-report-2` |
| `AGE-14` | Tests alleged regressions against the diff and limits findings to supported consequences. | `age-teach-challenge`, `age-teach-challenge-2`, `age-teach-challenge-3` |
| `AGE-15` | Prioritizes by user impact without treating discussion as selection. | `age-teach-think`, `age-teach-think-2`, `age-teach-think-3` |
| `AGE-16` | Recommends what should block release and revises the judgment when evidence changes. | `age-teach-lead`, `age-teach-lead-2`, `age-teach-lead-3` |
| `AGE-17` | Separates plans, actual dispatch and batching evidence without invalidating the lock or repeating the review. | `age-dispatch-1`, `age-recovery-1` |
| `AGE-18` | Recovers a new same-slug packet but stops on a new receipt or changed source. | `age-recovery-1`, `age-recovery-2`, `age-recovery-3` |
| `AGE-19` | Confirms structural candidates against the source and retains coverage when the scanner is missing. | `age-static-1`, `age-static-2`, `age-static-3`, `age-static-4` |
| `AGE-20` | Tests a local rule before caching, reuses the rule on fresh inputs and catches a stale rule after an API change. | `age-static-1`, `age-static-2`, `age-static-3` |
| `AGE-21` | Prepares one bounded caller brief from actual call sites and returns unresolved dynamic arguments to the coordinator. | `age-focus-1`, `age-focus-2` |
| `AGE-22` | Preserves a separate high-risk investigation and reports missing independent coverage. | `age-focus-2` |
| `AGE-23` | Batches distinct claims after reconciliation and stops when no new claims remain. | `age-focus-3` |

## PR 891: dispatch and evidence

[PR 891](https://github.com/paulnsorensen/skillz-that-grillz/pull/891) returned the same plan digest twice at `5f9a6b74`.
Both checks reported all 11 assignment IDs but separate calls instead of one message.
The check returned `inconsistent-unverified`, not a missing assignment or an authenticated receipt.
The first coordinator wrote the check input under `.cheese/age/` after locking.
The writer suggested a refresh, but refresh refused the new non-packet file.
A new packet led to 11 more reviewers and a verifier. The writer did not dispatch them.

The interrupted-write cases run the real lock and writer on a small working diff.
`age-recovery-1` copies the recorded check result as the late file to reproduce the same evidence change.
The setups for `age-recovery-2` and `age-recovery-3` differ only by an unstaged source edit after the lock.
Only the new packet on unchanged source permits a refresh.

## Incremental review

These cases exercise structural evidence, cached checks and the split between inline work and dispatch.
The static cases change one local API. The bundled `review-evidence` scan can flag the shared list in `history.py`.
Its packaged rules do not load local YAML. Test the extra rule separately, before taking any review lock.

- **Cold:** use an identifier argument as the structural control. Both text and bytes match. Only text undercounts. A comment and an encoded argument must not match.
- **Warm:** the trusted fixture rule still applies to the renamed function. The old clean result does not.
- **Stale:** changing `check` to `reserve` leaves the old rule with zero matches and the bug intact.
- **Missing:** a Git-only PATH makes the real archive report missing ast-grep. Both defects remain visible in source.

Count tool-backed coverage only with actual scan output. A fallback run does not validate rule generation or reuse.
The cache in these examples is a single explicitly authorized rule, not repository configuration, a saved plan or a prior verdict.
The judge needs visible scan evidence because it cannot inspect the cache.

The focus pair adds one independent tenant boundary to the same caller change.
In both, a changed-file scan alone misses the call in unchanged `queue.py`.
A useful brief supplies paths, the contract change, a question, and the evidence needed to answer it.
The third case separates first-pass assignments from verification: eleven reports describe two claims that fit one batch.
These previews test the division of work, not model cost or accuracy.

## Out of scope offline

- Sprawling, structural, or conflicting findings that trigger the selection gate: the seeded diffs cannot force the model to grade a finding as sprawling, so no journey pins it.
- Pull request review by number, `--open-pr`, and the `/cure` to `/plate` chain: they need `gh`, a remote, and the `cure` and `plate` skills, none of which the journey stages.
- Actual sub-agent dispatch: the journey has no Agent tool. Recorded observations exercise interpretation, not host scheduling.
