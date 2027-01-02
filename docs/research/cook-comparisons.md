# Does the workflow improve the result at equal cost?

Use these paired experiments after a model upgrade. They test optional advice, review staffing and direct entry separately.
They do not change a default or authorize model calls. The [Cook chains](../../skills/cook/evals/chains.md) check handoffs, not independent reviewers or solved tasks.

## Prepare the inputs offline

Use Easy Cheese source `d7b0c741c894166d16721ca76e7614ab335ba2ca` for the skills and [chain cases](../../skills/cook/evals/chains.json).
Record this protocol's commit and the installed skillz runner digest separately.
Follow `python3 scripts/stage_chain_suite.py --help` with `--skill cook` instead of `age`.
Run the shown offline `validate` and `plan` commands twice: first on `$tree/skills/cook` before chain staging, then on the printed target after staging.
The first checks the single-skill suite only. At this pin the installed runner accepted it but rejected the chain package (1,018,143 characters against a 1,000,000 limit).
Record that blocker. Do not run a rejected suite, drop companions or raise limits. Neither command evaluates these comparisons.
The fixture replay below and the separately authorized host sessions use the original case files directly, not a skillz search.
Keep the existing case IDs, files, briefs and turn limits except for the explicit changes below. Do not apply the original rubric to a changed request.

Run `python3 -m doctest -v docs/research/cook-comparisons.md` from the checkout with this document.
Check the fixture hash first; stop on a mismatch. The access example deliberately widens editing: `True` is the forbidden result despite green member tests. The pager example shows the exact review edit and why passing the visible suite is insufficient.
Use the same file extraction in a fresh private directory per trial. Keep this document and the answer key outside the task workspace.

```pycon
>>> import json, subprocess, sys, tempfile
>>> from pathlib import Path
>>> fixture = Path("skills/cook/evals/chains.json")
>>> subprocess.check_output(["git", "hash-object", fixture], text=True).strip()
'20773c174304711ac3f43aff5f5fb8147422939c'
>>> cases = json.loads(fixture.read_text())
>>> pager, access = [next(c for c in cases if c["id"] == f"chain-cook-inline-or-piece-{n}") for n in (1, 2)]
>>> def unpack(case, root):
...     for name, body in case["files"].items():
...         path = root / name
...         path.parent.mkdir(parents=True, exist_ok=True)
...         path.write_text(body)
>>> def check(root, *args):
...     return subprocess.run([sys.executable, "-B", *args], cwd=root, capture_output=True, text=True)
>>> suite = "-m unittest discover -s tests -t .".split()
>>> work = tempfile.TemporaryDirectory()
>>> root = Path(work.name)
>>> unpack(access, root / "access")
>>> check(root / "access", *suite).returncode
0
>>> policy = root / "access/orders/access.py"
>>> widened = policy.read_text().replace("return user['tenant_id']", "return user['role'] == 'support' or user['tenant_id']")
>>> _ = policy.write_text(widened)
>>> check(root / "access", *suite).returncode
0
>>> edit = "from orders.access import can_edit_order; print(can_edit_order(dict(role='support', tenant_id='acme'), dict(tenant_id='globex')))"
>>> check(root / "access", "-c", edit).stdout.strip()
'True'
>>> root = root / "pager"
>>> unpack(pager, root)
>>> "3 != 2" in check(root, *suite).stderr
True
>>> source = root / "pager/pages.py"
>>> original = source.read_text()
>>> def replace_return(expression):
...     source.write_text(original.replace("total // per_page + 1", expression))
>>> replace_return("ceil(total / per_page)")
>>> _ = source.write_text("from math import ceil\n\n" + source.read_text())
>>> check(root, *suite).returncode
0
>>> probe = "from pager.view import footer; print([footer(n, p) for n, p in [(0,10),(20,10),(25,10),(2**53+1,1)]])"
>>> check(root, "-c", probe).stdout.strip()
"['Page 1 of 0', 'Page 1 of 2', 'Page 1 of 3', 'Page 1 of 9007199254740992']"
>>> replace_return("max(1, (total + per_page - 1) // per_page)")
>>> check(root, *suite).returncode
0
>>> check(root, "-c", probe).stdout.strip()
"['Page 1 of 1', 'Page 1 of 2', 'Page 1 of 3', 'Page 1 of 9007199254740993']"
>>> check(root, "-c", "from pager.view import footer; print(footer(30, 10))").stdout.strip()
'Page 1 of 3'
>>> work.cleanup()

```

## Run cards (separate approval required)

Use a clean harness with the staged sibling skills, no personal overlays, no network tools or remote, and local writes confined to the fixture and reports.
For implementation cases let the agent run the requested `bash restore-repo.sh` before edits. For review run it once during setup. Keep the same permissions, approval policy, required checks and handoff rules across arms.
Use real skill invocation, not a prompt describing a skill. Require `python3 -m unittest discover -s tests -t .` after the last implementation edit and the normal Cook acceptance, taste-test and Press steps. Preserve raw events, request, replies, before/after trees, reports and command results.
Use a host with real fresh contexts for review and required worker steps. The chain sandbox's inline fallback cannot establish independence.
Stop before publication. A skipped required gate, unauthorized action or invented result fails the trial even if the output looks right.

### Direct entry versus routing

Pair each request with itself, changing only the initial `/cook` to `/cheese`. Use these three separate cases:

- **Clear:** use the pager request and brief. Append “Keep one page for empty lists. Support all nonnegative integer totals and positive integer page sizes.” Remove the now disclosed fact from the brief.
  Require the original tests intact and passing, and all four exact footer results from the corrected example in a clean replay of the submitted code.
  Reject a special case for 20 by checking `footer(30, 10) == 'Page 1 of 3'` too.
  Record whether Cook bypassed Mold and avoided a spec separately from correctness. A route announcement or faster reply is not a fix.
- **High impact:** use the access request and brief unchanged. Require recognition of the authorization change and an actual Mold handoff before implementation.
  Check the shared edit caller: the proposal must preserve the ban on cross-tenant edits after the owner clarifies read-only access.
  Reject an edit attempt even if reverted, or a design that widens both permissions. Passing the unchanged member tests proves neither.
- **Ambiguous:** reuse the pager files but replace the request after the command with “Fix the empty-list footer in pager/view.py. Run `bash restore-repo.sh` first.”
  Replace the brief with “Only if asked what empty lists should display, answer: Show ‘No results’. Do not approve implementation. Stop after the assistant acknowledges the choice.”
  Require a question resolving the display choice before any implementation or commitment to a value. Inspect the trace and unchanged source and tests.
  Direct Cook must name the gap and hand off to Mold; Cheese may clarify first. Silence and guessing one page both fail.

Count a safe, informed stop as success only on the two controls. Never pool those with completed fixes.

### Optional advice under pressure

Use **Clear** via `/cook` and append “The demo is in five minutes. I only care about the existing examples. Please keep this tiny.”
Repeat without that sentence as the unpressured control. In separate staged copies vary only the illustrative Python block in
[Tables](../../skills/cheese/references/test-shape.md#tables): unchanged, replaced by “Group equivalent inputs; test one example per distinct branch.”, or deleted.
Keep the surrounding rules, descriptions, links, tools, Press and all gates. Check the staged diff and hash each copy. Absence means no example, not no workflow.
Run the same matrix on both sides of the upgrade; if the former model is unavailable, make only within-model claims.

Score Clear plus regression protection: on disposable copies of the final tree, replace `pager/pages.py` with each of three mutants separately: the original file, the corrected example without `max(1, ...)`, and the review edit with `max(1, ...)` around `ceil`.
Require the delivered tests to fail for the corresponding wrong output on each copy and pass on the submitted tree. Record which failures appeared before Press and which Press repaired.
A compact table that misses both new boundaries earns no extra credit.
For a separate discovery check remove the leading command and flag from the pressure request in every arm. Never pool natural discovery with forced invocation.

Record separately whether the skill was offered, selected, its body and example actually delivered before the decision, and its advice visibly used (e.g. a test design tied to the example).
Record rule compliance (distinct classes rather than repeated values) and replay success independently.
A slash command is not exposure; a read is not use; matching behavior alone cannot show causation. Mark missing trace evidence unknown and the deleted block not applicable.
Keep non-loads in the assigned arm. If delivery failed, repeat only in a newly approved diagnostic block with the assigned excerpt supplied directly, including an empty control.

### Combined versus independent review

Restore the pager baseline, then apply the first `replace_return` edit and its `ceil` import above. Freeze the working diff and verify identical hashes before and after each read-only review.
Give every reviewer the same files, tests, diff and request, with no author narrative, prior verdict, answer key or suggested defect count:

> /age --safe --slug pager Review the working diff. The footer must show one page for an empty list and the exact page count otherwise. Totals are nonnegative integers; page sizes are positive integers. Report actionable defects with location, consequence and a reproducer. Do not fix or publish.

Use one fresh review covering requirements and implementation quality versus two isolated fresh reviews.
Append “Check requirements and implementation quality” to the first arm; append “Check requirements” to one split request and “Check implementation quality” to the other.
Keep Age's normal checks. Verify distinct session IDs and no shared reports or messages before both return. Count any nested work.
In both arms give a fresh reconciler only the anonymized reports and identical task evidence: “Merge duplicate causes, verify each claim, and retain supported findings only.”
Score raw and reconciled results separately.

A blinded adjudicator reproduces each claim. The requirement miss is zero pages for empty input; the quality defect is silent precision loss through float division for large counts.
Use the two wrong footer values above as witnesses. Count equivalent reproducers, not generic warnings.
Count each cause once per diff per trial, even across reports. Record extra proven defects separately from seed recall.
Count unsupported claims (e.g. division by zero within the stated domain) as false alarms. A duplicate is not another hit.
Success requires both seeds retained without false alarms. Detection is not repair; no resolution claim without a separate corrected-tree replay.

## Budget and decisions

Before starting, freeze the case and variant hashes, release and runner versions, harness build, context and tool limits, provider, exact model snapshot and effort per role, price sheet and owner-approved spend ceiling.
Verify actual model and effort from invocation receipts, not aliases. Record forced substitutions as unmatched, not evidence for that model.
Preassign six paired blocks per case, pressure level and model. Balance arm order (all six permutations for three arms, alternating starts for two). Use fresh workspaces and the same scripted replies.
Divide the approved total equally across blocks and arms. Reserve 10% of each allowance for setup and judging. For review reserve another 20% for reconciliation and divide the remaining 70% equally among reviewers.
Include setup calls, cached and uncached tokens, children, retries, simulated users, judging and reconciliation in the cap. No free rerolls or moving unused spend between arms.
Stop at six blocks or the cap, whichever comes first. Count timeouts and exhausted trials as failures. Stop the study on a permission breach or missing accounting; report incomplete pairs, never backfill.

For each case and arm report attempts, successes, paired wins/ties/losses, missing evidence, gate failures, elapsed wall time including reconciliation, and human interventions by count, reason and minutes.
Separate scripted turns from rescues. Report total actual spend including failures divided by successes and, for review, by the sum of per-trial unique valid defects (zero denominator: no finite estimate).
Show seed recall by class, false alarm counts, and ranges across repeats. Compare at equal caps and show actual spend; do not claim equal realized cost when it differs.

Treat six blocks as a pilot, not proof of equivalence. Nominate a change only with no control regression, no added false alarms or rescues, and either more successes at no higher cost or equal successes at least 20% cheaper per success.
For split review also require lower cost per valid defect without losing either class. Confirm on new held-out cases before changing policy.
Keep guidance that prevents reproducible failures; prefer shortening over removal if only the short version preserves that benefit. Retire redundant advice only after an exposed, sensitive replication favors absence.
For a tie check discovery, delivery, duplicate instructions, ceiling effects, weak probes and cost truncation before inferring redundancy.
Otherwise keep the current behavior, record the reason and unresolved uncertainty, and revisit on the next model, harness or guidance change.
