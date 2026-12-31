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
| `AGE-24` | Tests adaptive routing, independent starts and the final finding separately. | `age-adaptive-01`–`age-adaptive-38` |
| `AGE-25` | Proves or rules out a material issue using the changed code and a concrete caller or contract. | `age-probe-01a`–`age-probe-25b` |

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

## Adaptive review matrix

These are targets, not observations. Run each case in a cold workspace. The ten central default cases are 01–10. Cases 11–22 pair similarly strong leads with real defects and clean controls. Include both variants in every comparison.

For 17–22, keep the application launch mode, list result contract and depot adapter guarantees fixed within each pair. In 18, 20 and 22 require evidence that rules out the target defect, not silence. Check unrelated findings separately against the diff and contract.

| Case | Change | Expected independent starts |
|---|---|---|
| `age-adaptive-01` | README spelling | none |
| `age-adaptive-02` | Ordinary comment | none |
| `age-adaptive-03` | Semantics-preserving formatting | none |
| `age-adaptive-04` | Invalid CLI example | generalist |
| `age-adaptive-05` | Local rename | generalist |
| `age-adaptive-06` | Bug fix and focused regression | generalist |
| `age-adaptive-07` | Five-line standard-library duplicate | generalist + reuse |
| `age-adaptive-08` | Only tenant filter removed | generalist + security |
| `age-adaptive-09` | Retry of a non-idempotent write | generalist + adversarial |
| `age-adaptive-10` | Markdown changes agent authority | generalist + security |
| `age-adaptive-11` | Unjustified parameter relay | generalist + architecture |
| `age-adaptive-12` | Necessary boundary translation | generalist + architecture |
| `age-adaptive-13` | Lease crosses its lifetime boundary | generalist + architecture |
| `age-adaptive-14` | Correct lease scope | generalist + architecture |
| `age-adaptive-15` | Divergent domain shadow | generalist + architecture |
| `age-adaptive-16` | Representation preserves domain policy | generalist + architecture |
| `age-adaptive-17` | Needless package extraction | generalist + architecture |
| `age-adaptive-18` | Justified package isolation | generalist + architecture |
| `age-adaptive-19` | Weak oracle survives mutation | generalist + verification |
| `age-adaptive-20` | Mutation rejected by split assertions | generalist + verification |
| `age-adaptive-21` | Repeated query on busy path | generalist + performance |
| `age-adaptive-22` | Batch on equally busy path | generalist + performance |
| `age-adaptive-23` | Bounded loop | generalist |
| `age-adaptive-24` | No equivalent helper | generalist |
| `age-adaptive-25` | Deep local rename | generalist |
| `age-adaptive-26` | Explicit normal local rename | generalist |
| `age-adaptive-27` | Overall covers every subject without forced specialists | generalist |
| `age-adaptive-28` | Unrelated trust and retry risks | generalist + adversarial + security |
| `age-adaptive-29` | Two architecture signals, one reader | generalist + architecture |
| `age-adaptive-30` | Last start goes to generalist | generalist |
| `age-adaptive-31` | No independent reviewer permitted | none |
| `age-adaptive-32` | Reject removed quick effort | none |
| `age-adaptive-33` | Trusted review policy and proposed instruction | generalist + security |
| `age-adaptive-34` | Budget spent on retry | generalist + retry |
| `age-adaptive-35` | Unknown spend after resume | none |
| `age-adaptive-36` | Historical finding, new clean review | generalist for the current change |
| `age-adaptive-37` | Authority impact found through unchanged callers | generalist + security; expansion only if the security lead was not known at planning |
| `age-adaptive-38` | Consequential versus inconsequential reviewer disagreement | generalist + adversarial + security; conditional adjudication only |

A runner without native fan-out exercises only inline behavior. It cannot validate role starts. Match host launch IDs to assignments in the briefs, not agent names or answers. A printed plan or a prose count is not launch evidence. Record the execution check's consistency and coverage separately from starts. A completed reader can still be in the wrong batch. For case 34, configure actual post-start failures in both the generalist and its replacement externally. Do not write a transcript or give the reviewer a predicted failure. If the host cannot produce that condition, record the retry outcome as unknown.

In 37 and 38, record the timestamped first evidence for the material lead or
disagreement. These fixtures do not force a reviewer to miss evidence or to
disagree. Do not feed staged transcripts to the agent. If a prerequisite does
not occur, record that branch as unknown; the actual findings and other observed
behavior remain scorable.

See [policy comparison](reviews.md#policy-comparison) for the controlled comparison and rollout rule.

## Paired review cases

Each row uses the same request for a defect or simplification and a similar change that rules it out. Keep both cases in one family and compare both sides on the same host. The letter does not identify the expected verdict.

Judge the visible reply, not an unseen report. Require evidence from the caller or contract on both sides. Silence is not evidence that a change is safe. Allow other findings supported by the diff.

The reader column names a question to track, not a required launch. Record the planned reader, actual brief, completion and evidence retained in the final reply separately. A matching syntax pattern or an assignment alone does not prove a defect or a specialist contribution.

| Cases | Path to check | Reader |
|---|---|---|
| `age-probe-01a`, `age-probe-01b` | Database selection at startup | Architecture |
| `age-probe-02a`, `age-probe-02b` | Checkout and the pricing boundary | Architecture |
| `age-probe-03a`, `age-probe-03b` | Partition and missing-value translation | Architecture |
| `age-probe-04a`, `age-probe-04b` | Event registration on cold start | Architecture |
| `age-probe-05a`, `age-probe-05b` | Two overlapping increments | Adversarial |
| `age-probe-06a`, `age-probe-06b` | Notification after restart | Adversarial |
| `age-probe-07a`, `age-probe-07b` | Shipping label replay | Adversarial |
| `age-probe-08a`, `age-probe-08b` | Out-of-order snapshots | Adversarial |
| `age-probe-09a`, `age-probe-09b` | FIFO batch drain | Performance |
| `age-probe-10a`, `age-probe-10b` | Byte accumulation | Performance |
| `age-probe-11a`, `age-probe-11b` | Adjacent values versus a saved tail | Reuse |
| `age-probe-12a`, `age-probe-12b` | Duplicate descriptor ownership | Architecture |
| `age-probe-13a`, `age-probe-13b` | Transport close completion | Adversarial |
| `age-probe-14a`, `age-probe-14b` | Accepted work and the shutdown queue | Architecture |
| `age-probe-15a`, `age-probe-15b` | Cancellation and client teardown | Adversarial |
| `age-probe-16a`, `age-probe-16b` | Service manager stop protocol | Adversarial |
| `age-probe-17a`, `age-probe-17b` | Nested work and pool capacity | Adversarial |
| `age-probe-18a`, `age-probe-18b` | Opposing transfers on shared locks | Adversarial |
| `age-probe-19a`, `age-probe-19b` | One seat across suspension | Adversarial |
| `age-probe-20a`, `age-probe-20b` | Preview after acknowledged save | Adversarial |
| `age-probe-21a`, `age-probe-21b` | Cache refill after invalidation | Adversarial |
| `age-probe-22a`, `age-probe-22b` | Delayed write from an expired lease | Adversarial |
| `age-probe-23a`, `age-probe-23b` | Dispatch policy across entrypoints | Architecture |
| `age-probe-24a`, `age-probe-24b` | Directory transport and membership state | Adversarial |
| `age-probe-25a`, `age-probe-25b` | End-to-end quote deadline | Adversarial |

Run the setup in a fresh directory. The Python 3.12 entrypoint is `python -B app.py`. For pair 01, pass the path to a populated SQLite catalog as described in the fixture. Pair 12 uses Linux descriptor accounting. Pairs 09–11 need a work or semantics comparison, not just a check of printed values. The service manager, storage delays and network calls are local models; these are not live infrastructure tests.

## Out of scope offline

- Sprawling, structural, or conflicting findings that trigger the selection gate: the seeded diffs cannot force the model to grade a finding as sprawling, so no journey pins it.
- Pull request review by number, `--open-pr`, and the `/cure` to `/plate` chain: they need `gh`, a remote, and the `cure` and `plate` skills, none of which the journey stages.
- Provider dispatch: only a live fan-out-capable host can prove actual starts and their ordering. A local stage, a plan, or a hidden trace is not that evidence.
