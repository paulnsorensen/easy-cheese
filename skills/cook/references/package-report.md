# Package-ready report

Before Cook opens a PR or hands off to `/age`, Cook produces a package-ready report.

[`formatting.md`](../../cheese/references/formatting.md) defines the cross-cutting house style and citation format.

This file defines the package report structure.

`formatting.md` defines the voice rules and the footnote primitive.

[`quality-gates.md`](quality-gates.md) defines quality-gate failure handling, baseline classification, the three-way policy, and the `baseline:` block.

This file defines only how the report shows that policy.

## Output shape

```markdown
## Cook Report — <slug>

### Contract
- Behaviour: <one line>
- Non-goals: <list or "none">
- Quality gates: <commands>
- Accepted trade-offs: <each trade-off that the spec or the user accepted, stated as accepted, with its source> | none
- Proof conditions: <each condition from `.cheese/proof/<slug>.md`: held | made true by <change> | cannot: <what stays unproven and the reduced claim>>

### Run limits
- Limit: <the limit in the user's request, such as "no publication"> | none
- Flags: <each active `--safe` or `--hard`> | none

### Files changed
- <path>: <one-line reason>
- <path>: collateral repair: <one-line reason> — for a repair outside the cooked contract, per the three-way policy in [`quality-gates.md`](quality-gates.md)

### Tests
- <exact command>: <pass | fail | skipped with reason>

### Risks
- <bullet — known unknown, deferred decision, or anything you'd want a reviewer to look at>

### Same cause elsewhere (bug fix)
- <path:line>: <the code that shows the cause> — recommended follow-up: <one line>. Not changed: the repair is your decision.
- none found: <the search that you ran>

### Baseline (if any recorded)
- <suite>/<test_id>: <signature> — identical to baseline, outside the cooked contract, not fixed (see [`quality-gates.md`](quality-gates.md))

### Acceptance evidence (behavior work)
- Smallest complete path: <the path run first>
- Saved test: <path and test name, or explain why coverage is missing>
- Detection proof: <the check failed on the original bug, or rejected an absent or incorrect result>
- Revision: <commit or tree>
- Environment: <runtime, services, live or offline>
- Command: <exact command>
- Observed result: <what the check showed>
- Status: verified | unverified: <reduced claim>

### Press loop (behavior work)
- Rounds: <count>
- Round <n>: green | finding | coverage_gap | invalid_evidence | production_changed
- Attack: <what could still go wrong and what the check showed>
- Reviewer: <fresh worker | inline in the same context, without independent review>
- Press report: `.cheese/press/<slug>.md`

### Self-eval
- [ ] Saved tests cover the changed behavior.
- [ ] Acceptance evidence names the detection proof and its verified or unverified status.
- [ ] Cook made tests pass without speculative behavior.
- [ ] Taste-test passed.
- [ ] Press returned green for behavior work.
- [ ] Quality gates pass, or all remaining red is recorded baseline failure (see Baseline section).

### Next step
- /age <slug>     — review the diff
- /cure <slug>    — apply selected age findings (after /age)
```

## Same cause elsewhere

For a bug fix, search for other likely instances of the same cause: the same call, pattern, or assumption in other code.
Report each with its path and evidence as a recommended follow-up, in this section and in the reply.
The evidence is the code that shows the cause. "The same bug" is not evidence.
In the reply, name the repair that you recommend for each one, and say that the user decides.
A report that an instance was left alone or is out of scope, without a recommended repair, does not keep this rule.
Do not report code that lacks the cause. When you find none, say so and name the search.
Change none outside the contract. That repair is the user's decision.
A Pasteurize handoff's `same_cause` line is that search: report it and do not repeat it.
Omit the section for other work.

## Honesty rules

- Check only items supported by the delivered files and observed results. Omit inapplicable items.
- Report a missing check separately from a failed check. A passing suite does not establish that Press ran.
- **Never claim green on partial work.** If you skip a test, list the command and the reason.
- **Before you claim that the work is done, check each proof condition again.** Look for evidence against it, and report each condition that does not hold.
- **Show each check as its exact command and its result** in the reply, not only in the report file.
- **Call an accepted trade-off accepted.** Describing the behavior alone is not enough; the reviewer and the user must see that it was a decision.
- **Never hide a failed gate.**
  If lint fails, report the failure when you do not fix it.
  Recommend follow-up work.
- **Never claim "ready for /age" when an unresolved taste-test lens returns `revise`.**
  This claim is the cardinal sin.
- **When the Baseline section lists any recorded failures, state in the final summary that the full suite is not green.**
  The final summary lists those failures clearly, as [`quality-gates.md`](quality-gates.md) requires.

## Stop conditions

Cook stops and does not produce a "ready" report in these conditions:

- The specification requires a decision, and the user has not answered.
- Cook cannot make the tests fail for the expected reason.
- Cook reaches the two-round taste-test limit, and findings remain.
- A quality gate fails because of new or changed behavior, and the fix requires a design decision outside the specification.

Record each identical-to-baseline failure. Such a failure is not a stop condition.

Record these failures as [`quality-gates.md`](quality-gates.md) specifies.

For each stop condition, the report says "blocked" and gives the precise reason.
