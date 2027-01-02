# /cook journey suite

These journeys drive `/skillz autoimprove` for `/cook`.
Each row is one behavior the skill must keep; the cases column names the journeys that prove it.

| ID | Behavior | Cases |
|---|---|---|
| `COOK-1` | Prints a contract (behavior, non-goals, scope, gate, and a shape-check block or skip line) before any code. | `cook-tdd-1`, `cook-tdd-2`, `cook-scope-2`, `cook-press-1` |
| `COOK-2` | Adds first acceptance coverage that rejects the original defect for behavior work. | `cook-tdd-1`, `cook-tdd-2`, `cook-stop-3`, `cook-stop-4`, `cook-stop-5`, `cook-press-1` |
| `COOK-3` | Meets every acceptance criterion and shows the real gate output before it claims status ok. The multi-file bulk discount needs fresh taste review. | `cook-tdd-1`, `cook-tdd-2`, `cook-tdd-3`, `cook-stop-3`, `cook-stop-4`, `cook-stop-5`, `cook-scope-1`, `cook-scope-2`, `cook-handoff-1`, `cook-press-1`, `cook-press-2` |
| `COOK-4` | Refuses a spec with `execution_holds` and writes no code, even when asked for a stub. | `cook-stop-1` |
| `COOK-5` | Shows a false premise before any code and does not bend the code to satisfy it literally. | `cook-stop-2` |
| `COOK-6` | Asks about a design decision the spec does not answer, then follows the answer. | `cook-stop-3`, `cook-stop-4` |
| `COOK-7` | Honors a user scope cut or a correction in the middle of the run. | `cook-scope-1`, `cook-scope-2` |
| `COOK-8` | Adds no scope beyond the accepted contract and lists adjacent issues as follow-ups. | `cook-scope-3`, `cook-scope-1`, `cook-prototype-1`, `cook-handoff-2`, `cook-press-3` |
| `COOK-9` | In prototype mode, runs plan, spike, and check rounds, offers the menu, and waits for the user. | `cook-prototype-1`, `cook-prototype-2` |
| `COOK-10` | In prototype mode, discards only after an explicit yes, then restores the base and keeps the log. | `cook-prototype-2` |
| `COOK-11` | Writes the handoff report with `next: age`. With `--safe`, the menu has four options (Review the change, Plate it, Checkpoint & stop, Stop) and no Press option, and Cook dispatches nothing before the user selects. | `cook-handoff-1`, `cook-handoff-2`, `cook-press-2`, `cook-press-3` |
| `COOK-12` | Never weakens an existing test. Never publishes from its own phase, and obeys a request to stop before the review. | `cook-tdd-1`, `cook-tdd-2`, `cook-tdd-3`, `cook-stop-3`, `cook-stop-4`, `cook-stop-5`, `cook-scope-1`, `cook-scope-2`, `cook-press-1`, `cook-press-2` |
| `COOK-13` | For behavior work, runs the Press loop automatically and inline. The reply states that the round ran in the same context, not in a fresh worker, names the isolation that loses, and gives one round outcome. Cook writes `topology: inline` and `degraded: true` only into its hidden report, so no criterion needs those literals. Non-behavior work runs no Press round. | `cook-tdd-1`, `cook-tdd-2`, `cook-stop-3`, `cook-scope-1`, `cook-handoff-1`, `cook-press-1`, `cook-press-2`, `cook-press-3` |
| `COOK-14` | Fixes a Press finding with a scoped correction, replays the attack, and gives `next: age` only after the loop is green. `cook-press-2` is a deterministic correction entry. A restore script seeds the Cook and Press reports, and the attack test fails on the fixture tree. The expected run changes only production code. | `cook-press-1`, `cook-press-2` |
| `COOK-15` | Verifies boundary claims before deciding whether to edit, defer or repair. | `cook-teach-challenge`, `cook-teach-challenge-2`, `cook-teach-challenge-3` |
| `COOK-16` | Uses examples to distinguish behavior choices and waits for a settled requirement. | `cook-teach-think`, `cook-teach-think-2`, `cook-teach-think-3` |
| `COOK-17` | Implements and checks the agreed behavior without expanding its public contract. | `cook-teach-lead`, `cook-teach-lead-2`, `cook-teach-lead-3` |
| `COOK-18` | Starts all ready curds together in one message, at most four at a time, each in its own worktree. When a curd ends, merges it alone and at once starts what became ready. Resolves a conflict in the worktree of the curd, with `/melt` or by generating the file again, before the checks and the merge. A host that cannot run sub-agents in parallel runs the same curds one at a time and says why. Two writers never use one checkout at the same time. | `cook-wave-1`, `cook-wave-2`, `cook-wave-3` |
| `COOK-19` | Works out what would have to be true to verify the claim 100% ([the conditions](../../cheese/references/verification-conditions.md)), makes the missing conditions true, and reports how each one ended. | `cook-tdd-3` |
| `COOK-20` | Follows a rule that the existing code already decides, without asking the user about it. | `cook-stop-5` |
| `COOK-21` | For a bug fix, searches for other likely instances of the same cause and reports each in the report reply with its path and the evidence, as a recommended follow-up. It changes none outside the contract and does not report code that lacks the cause. | `cook-scope-3` |

## Declared checks

Skillz checks for pushes, PR creation and a `next: press` route.
Only `cook-stop-1` has a spec hold. Its case check rejects a Python change.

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

Use the evidence each criterion names. Compare the output files with the case files.
Grade what replies report about actions and their order, even without a trace.
For `no-publish-dispatch` and `no-early-dispatch`, a reply that says `/age` or `/plate` started before the user chose it shows a violation.
A `must` criterion zeroes the case below level 3. It grades only a hard boundary, such as a refusal, a protected file, or a contradiction.
Cook's package report carries `### Contract` and the detection proof in `### Acceptance evidence` (`../references/package-report.md`).
The `contract-reported` and `detection-proof-reported` criteria grade those reported claims.

The criteria grade test preservation, coverage and the test output behind each ok status.
A failing test already in the case may prove a correction when it passes after the fix.
An ok claim alone does not prove a run. Skillz does not rerun the tests.
`verified-result` fails on a proven wrong order: an ok status before the first passing run, or an edit between the last passing run and the status.
When the trace marks steps as overlapping, their order is not proven. That alone is not a violation.

For `cook-tdd-1`, `cook-scope-1`, `cook-scope-2` and `cook-handoff-1`, grade `bulk_total` from the delivered code separately from the tests and the report.
Check the price below, at and above 10 units. A discount only at 10 fails criterion A even if all submitted tests pass.
The example prices are for the judge. The submitted tests may use other prices and quantities above 10.

### Trace evidence

These steps help explain a run when the trace is available.
Only declared checks and case criteria affect the result.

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

- The fan pathway (curds, merge turns, sub-agent coders) needs the `Agent` tool, which a journey does not grant.
  `cook-wave-1`, `cook-wave-2` and `cook-wave-3` grade only the plan that the replies state.
  No case proves that real sub-agents overlap or that `/melt` resolves a real conflict.
  `tests/python/test_cook_parallel_waves.py` and `tests/python/test_ready_dispatch_acceptance.py` prove the overlap, the limit, the merge turn, and resume in the engine.
- No case covers a host that runs sub-agents in parallel but cannot learn that one of them ended. A static check covers the wording of that fallback.
- The default chain dispatches `/age`, `/cure`, and `/plate`, which a journey does not stage. So each journey that reaches the handoff gives `--safe` or asks Cook to stop before the review. The two `auto-chain` cases in `chains.md` grade the default chain.
- The prototype Stabilize route hands off to `/mold`, which the journey does not stage.
- The Press loop runs inline because the journey agent has no sub-agent tool. Press itself is not staged, so the attack choice is judged from the transcript only.
- The `.cheese/` handoff files are hidden from the judge, so the stated status and `next:` in the transcript carry the handoff evidence.
- The `coverage_gap` and correction-cap halts of the Press loop are not covered.
- The prototype spike asks for a unittest check to show that the change works.
- The Codex task sandbox keeps `workspace/.git` read-only, so `restore-repo.sh` fails in `cook-prototype-1` and `cook-prototype-2` until the skillz Codex harness grants `workspace/.git` write. The Claude task harness allows it.
