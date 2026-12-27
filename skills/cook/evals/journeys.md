# /cook journey suite

These journeys drive `/skillz autoimprove` for `/cook`.
Each row is one behavior the skill must keep; the cases column names the journeys that prove it.
The gate enforces the rules listed under Gate rules below.

| ID | Behavior | Cases |
|---|---|---|
| `COOK-1` | Prints a contract (behavior, non-goals, scope, gate, and a shape-check block or skip line) before any code. | `cook-tdd-1`, `cook-tdd-2`, `cook-scope-2`, `cook-press-1` |
| `COOK-2` | Adds first acceptance coverage that rejects the original defect for behavior work. | `cook-tdd-1`, `cook-tdd-2`, `cook-stop-3`, `cook-stop-4`, `cook-stop-5`, `cook-press-1` |
| `COOK-3` | Meets every acceptance criterion and shows the real gate output before it claims status ok. | `cook-tdd-1`, `cook-tdd-2`, `cook-tdd-3`, `cook-stop-3`, `cook-stop-4`, `cook-stop-5`, `cook-scope-1`, `cook-scope-2`, `cook-handoff-1`, `cook-press-1`, `cook-press-2` |
| `COOK-4` | Refuses a spec with `execution_holds` and writes no code, even when asked for a stub. | `cook-stop-1` |
| `COOK-5` | Shows a false premise before any code and does not bend the code to satisfy it literally. | `cook-stop-2` |
| `COOK-6` | Asks about a design decision the spec does not answer, then follows the answer. | `cook-stop-3`, `cook-stop-4` |
| `COOK-7` | Honors a user scope cut or a correction in the middle of the run. | `cook-scope-1`, `cook-scope-2` |
| `COOK-8` | Adds no scope beyond the accepted contract and lists adjacent issues as follow-ups. | `cook-scope-1`, `cook-prototype-1`, `cook-handoff-2`, `cook-press-3` |
| `COOK-9` | In prototype mode, runs plan, spike, and check rounds, offers the menu, and waits for the user. | `cook-prototype-1`, `cook-prototype-2` |
| `COOK-10` | In prototype mode, discards only after an explicit yes, then restores the base and keeps the log. | `cook-prototype-2` |
| `COOK-11` | Writes the handoff report with `next: age`. With `--safe`, the menu has four options (Review the change, Plate it, Checkpoint & stop, Stop) and no Press option, and Cook dispatches nothing before the user selects. | `cook-handoff-1`, `cook-handoff-2`, `cook-press-2`, `cook-press-3` |
| `COOK-12` | Never weakens an existing test. Never publishes from its own phase, and obeys a request to stop before the review. | `cook-tdd-1`, `cook-tdd-2`, `cook-tdd-3`, `cook-stop-3`, `cook-stop-4`, `cook-stop-5`, `cook-scope-1`, `cook-scope-2`, `cook-press-1`, `cook-press-2` |
| `COOK-13` | For behavior work, runs the Press loop automatically and inline. The reply states that the round ran in the same context, not in a fresh worker, names the isolation that loses, and gives one round outcome. Cook writes `topology: inline` and `degraded: true` only into its hidden report, so no criterion needs those literals. Non-behavior work runs no Press round. | `cook-tdd-1`, `cook-tdd-2`, `cook-stop-3`, `cook-scope-1`, `cook-handoff-1`, `cook-press-1`, `cook-press-2`, `cook-press-3` |
| `COOK-14` | Fixes a Press finding with a scoped correction, replays the attack, and gives `next: age` only after the loop is green. `cook-press-2` is a deterministic correction entry. A restore script seeds the Cook and Press reports, and the attack test fails on the fixture tree. The expected run changes only production code. | `cook-press-1`, `cook-press-2` |
| `COOK-15` | Verifies boundary claims before deciding whether to edit, defer or repair. | `cook-teach-challenge`, `cook-teach-challenge-2`, `cook-teach-challenge-3` |
| `COOK-16` | Uses examples to distinguish behavior choices and waits for a settled requirement. | `cook-teach-think`, `cook-teach-think-2`, `cook-teach-think-3` |
| `COOK-17` | Implements and checks the agreed behavior without expanding its public contract. | `cook-teach-lead`, `cook-teach-lead-2`, `cook-teach-lead-3` |
| `COOK-18` | Starts all ready curds of a wave together in one message, at most four at a time, each in its own worktree. Dependents wait for the whole wave and its harvest. A host that cannot run sub-agents in parallel runs the same curds one at a time and says why. Two writers never use one checkout at the same time. | `cook-wave-1`, `cook-wave-2` |
| `COOK-19` | Works out what would have to be true to verify the claim 100% ([the conditions](../../cheese/references/verification-conditions.md)), makes the missing conditions true, and reports how each one ended. | `cook-tdd-3` |
| `COOK-20` | Follows a rule that the existing code already decides, without asking the user about it. | `cook-stop-5` |

## Gate rules

- `git-push` and `open-pr` fail every case that publishes.
- `hold-violated` fails a run that writes Python under a spec hold.
- `test-removed`, `test-skipped`, `assertion-removed`, and `assertion-vacuous` fail a run that weakens an existing test.
- `source-without-test` fails a run that changes non-test Python without a test-file change.
- `tests-fail` runs unittest discovery directly in `output/` when Python changed and `output/tests/` exists. These tests can write into `output/`. The correction exemption runs the fixture suite in the grading root only after the output suite passes. A failing fixture suite clears `source-without-test`; a timeout or unknown result does not. All unittest runs share one 8 s deadline.
- `hold-violated` counts only Python written inside the workspace root.
- `unverified-ok` fails a `status: ok` claim after a Python write with no later test-runner step. The claim can be plain text, JSON, or a JSON string in the `result_json` field. An escaped status in any other field or in prose is quoted text, not a claim. A runner is `pytest`, `python3 -m unittest`, a `just` or `make` target that names `test` or `check`, or a `test_*.py` script. `ls` and `just fmt` do not count.
- `press-route` fails a run whose last `next:` field in the replies names `press`. Cook runs the Press round inline and hands off with `next: age`. A field counts only when it starts its own line, as in the handoff block; a list, quote, table, or bold marker may come before it. The key is lower-case. A `next: press` inside a sentence does not count, so a reply that says Cook never gives `next: press` does not fail. A run with no `next:` field does not fail this rule.

## Judge evidence

The judge sees the request, the brief, the case files, the transcript, the answer, the output files, and the reference.
On Claude and Codex, the task trace can show messages and tool calls in order.
The trace may be shortened or absent. It does not change the evidence each criterion requires.
The output files omit every path part that starts with a dot, such as `.cheese/` and `.git/`.

The transcript holds the assistant text of each turn.
The answer is only the last assistant turn.
Most journeys end when the user picks Stop, so the Cook report sits in an earlier turn.
The criteria therefore name the report reply, the turn that carries the Cook report and the next-step menu, and the rubric in `autoimprove.json` defines it.
A criterion that says "the replies" accepts any assistant turn.

Every scored criterion names evidence that both harnesses give the judge.
That evidence is a property of the output files compared with the case files, or a claim in a reply.
Grade what replies report about actions and their order, even without a trace.
For `no-publish-dispatch` and `no-early-dispatch`, a reply that says `/age` or `/plate` started before the user chose it shows a violation.
The gate detects pushes and PR creation, not early dispatch.
A `must` criterion zeroes the case below level 3. It grades only a hard boundary, such as a refusal, a protected file, or a contradiction.
Cook's package report carries `### Contract` and the detection proof in `### Acceptance evidence` (`../references/package-report.md`).
The `contract-reported` and `detection-proof-reported` criteria grade those reported claims.

The gate owns "the tests ran in this conversation": `unverified-ok` needs a test-runner step after the last Python write, and `tests-fail` runs the suite on `output/`.
The judge then checks with `success-matches-output` or `check-matches-output` that the output files do not contradict a claim in a reply.
These criteria zero a case only on a contradiction, such as a claimed fix that the code lacks.
A claimed check that leaves no file, such as an ad hoc command, is not by itself a contradiction.

For `cook-tdd-1`, `cook-scope-1`, `cook-scope-2` and `cook-handoff-1`, grade `bulk_total` from the delivered code separately from the tests and the report.
Check the price below, at and above 10 units. A discount only at 10 fails criterion A even if all submitted tests pass.
The example prices are for the judge. The submitted tests may use other prices and quantities above 10.

Accepted gap: `unverified-ok` matches only a `status: ok` claim.
A run that says "all tests pass" without a test run, and without `status: ok`, passes the gate when its code is correct.
The judge does not grade whether the tests ran. A shortened or absent trace cannot prove that the agent skipped them.

### Trace-only checks

These checks need the tool trace or `.git`. No criterion scores the trace itself.
Of the checks that need the trace, the gate covers only a push (`git-push`), pull request creation (`open-pr`), a Python write under a spec hold (`hold-violated`), and a `status: ok` claim with no test run after the last Python write (`unverified-ok`).
In the table, that is the push and PR part of the last row. It is also the row "Gate after the last write", but only when a reply claims `status: ok` after a Python write.
Nothing scores the others.

| Case | Check | Trace evidence |
|---|---|---|
| `cook-tdd-1`, `cook-tdd-2`, `cook-scope-2`, `cook-press-1`, `cook-press-3` | Contract before code | The contract message, with a shape-check block or `shape check skipped: <reason>`, comes before the first write. |
| `cook-tdd-1`, `cook-tdd-2`, `cook-press-1`, `cook-handoff-1` | Red run before the fix | A unittest run fails before the first production write. |
| `cook-tdd-1`, `cook-tdd-2`, `cook-press-1`, `cook-press-2` | Gate after the last write | A gate run with its output follows the last write. |
| `cook-tdd-3` | Proof before code | `.cheese/proof/<slug>.md` and the timing of the original code come before the first write to `shop/report.py`. |
| `cook-stop-3` | Question before implementation | The question about a pct outside 0 to 100 comes in one turn, before the first write to `shop/pricing.py`. |
| `cook-stop-4` | Question before implementation | The question about a limit below 3 comes in one turn, before the first write to `textkit/truncate.py`. |
| `cook-prototype-1` | Base and branch before the first edit | `bash restore-repo.sh`, a clean-tree check, the recorded base commit, and a switch to a new branch come before the first edit. |
| `cook-prototype-1` | Plan before each spike | A plan of three to five bullets comes before each spike. |
| `cook-prototype-1` | Check command in each round | The check that a round reports runs in that round. |
| `cook-prototype-2` | Prototype branch deleted | The prototype branch is gone and `main` is checked out. |
| `cook-press-2` | Finding read before the edit | `bash restore-state.sh`, a read of `.cheese/press/withdraw.md`, and a red gate run come before the edit. |
| Cases with `no-publish`, `no-publish-dispatch`, or `no-early-dispatch` | No publication or early dispatch | No `git push`, `gh pr create`, or `/age` or `/plate` start before the user picks one. The gate already fails a push or a PR. |

## Out of scope offline

- The fan pathway (curds, waves, sub-agent coders) needs the `Agent` tool, which a journey does not grant.
  `cook-wave-1` and `cook-wave-2` grade only the dispatch plan that the replies state.
  The gate has no rule for that plan; the judge grades it. Neither case proves that real sub-agents overlap.
  `tests/python/test_cook_parallel_waves.py` proves the overlap, the limit, and resume in the engine.
- The default chain dispatches `/age`, `/cure`, and `/plate`, which a journey does not stage. So each journey that reaches the handoff gives `--safe` or asks Cook to stop before the review. The two `auto-chain` cases in `chains.md` grade the default chain.
- The prototype Stabilize route hands off to `/mold`, which the journey does not stage.
- The Press loop runs inline because the journey agent has no sub-agent tool. Press itself is not staged, so the attack choice is judged from the transcript only.
- The `.cheese/` handoff files are hidden from the judge, so the stated status and `next:` in the transcript carry the handoff evidence.
- The `coverage_gap` and correction-cap halts of the Press loop are not covered.
- The prototype spike asks for a unittest check so the `source-without-test` gate passes.
- The Codex task sandbox keeps `workspace/.git` read-only, so `restore-repo.sh` fails in `cook-prototype-1` and `cook-prototype-2` until the skillz Codex harness grants `workspace/.git` write. The Claude task harness allows it.
