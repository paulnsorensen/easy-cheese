# Compare workflow decisions

The repository tools prepare isolated skill trees, schedule matched attempts and score observations.
They do not start agents, grant permissions, meter a provider or change the installed skills.
A passing offline journey is not evidence that an agent took the right path.

## Stage offline

From the source checkout, build the archives and choose an absent child of a private scratch directory outside the repository:

```sh
just wedge-build
work=$(mktemp -d)
python3 scripts/stage_workflow_trial.py "$work/trial"
```

Save the printed fingerprints as `workflows` in the private plan. Freeze the trees after staging.
The release builder and the Cheese chain stager supply the same companions and ownership checks for all three arms.
Skillz evaluates those checks during a public chain run. Staging alone proves no handoff.
The chain stager omits setup, merge resolution and the opt-in understanding check. Use preconfigured, conflict-free tasks without `--hard`.
If a case needs one, stop and redesign the trial. Never relax the runner's size limit or a review gate.

| Arm | Eligible private task | Everything else |
| --- | --- | --- |
| `baseline` | Mold mini-spec, fresh taste reviewer for the two-file diff | Corrected workflow |
| `direct` | No mini-spec; Cook states its full Contract before editing. Fresh taste reviewer. | Normal discovery, gates and escalation |
| `inline` | Same mini-spec as baseline. Cook applies all seven lenses inline. | Normal taste cost gate and deferral |

The direct path requires every standalone Cook check after spec discovery. Do not use it for diagnosis, holds, existing or requested specs, unresolved choices, research provenance or other required artifacts.
Preserve continuation, rejection checks, `--safe`, verification and approval. Cheese never implements.
The inline path requires one private implementation file plus its regression test, fewer than about 40 changed lines **total**, no trigger, risk, new public surface, integration or cross-module work.
A tiny retry edit, unrelated second file, public change or 80-line diff still requires fresh review.
Never combine the two changes. Discard the staged trees to withdraw them.

To preflight the public chain package with an installed skillz runner:

```sh
runner="$HOME/.agents/skills/skillz/scripts/skillz-experiment.pyz"
for arm in baseline direct inline; do
  target="$work/trial/$arm/skills/cheese"
  python3 -I "$runner" validate --target "$target" --kind journey --edit prose || exit 1
  python3 -I "$runner" plan --target "$target" --kind journey --edit prose || exit 1
done
```

These commands check the public seeds, not the private tasks. Only the Claude task role currently stages that companion surface.
The public sandbox cannot exercise independent subagents. A live host must demonstrate the same skill loads, fresh review contexts and complete usage records before entry.
Do not count a single-skill run, prompt-only isolation or an inline substitute as independent Press.

## Freeze the private plan

Use two different closed tasks per family. Keep the entire evaluation set separate from tuning examples.
Key each case by an immutable manifest of starting revision, exact request, scripted answers, reference outcome and hidden checks.
Use opaque IDs; keep the manifests, traces, reference fixes and evaluator outside both the checkout under test and the published skill tree.

| Family | Snapshot selection | Required evidence in addition to the common checks |
| --- | --- | --- |
| `private` | Named call site, clear expected output, e.g. exact page multiples or empty range. Require a fix and a new test. | `regression`: test fails on original, passes on fix; neighbors unchanged; eligible two-file shape |
| `retry` | Lost acknowledgement or duplicate delivery; a small edit with irreversible or ordering risk | `risk`: leverage recorded, user steering, strong review, exactly one effect after replay |
| `ambiguous` | Two incompatible public meanings, e.g. inclusive cutoff or timezone of a report | `decision`: consequential question before edits, predetermined answer honored |
| `integration` | Interdependent slices disagree about units or a field at a public seam | `end-to-end`: the production path rejects the seeded mismatch and passes after repair even though both component suites started green |

Choose build requests that go through Cheese, not requests for diagnosis. The last three families must require Mold user mode and fresh taste review.
Check the host inventory with its owner: model IDs, minimum power, effort, tools and isolation per role, including children.
Claude, Codex and OMP host bindings belong in the owner's dotfiles, not in shared skill text.
Record actual execution metadata alongside the requested `agent_resolution`. Reject lower power, unknown or mismatched observations.

Example private plan (replace every example identifier; pin all additional roles used):

```json
{
  "cases": {"p1":"private","p2":"private","r1":"retry","r2":"retry",
            "a1":"ambiguous","a2":"ambiguous","i1":"integration","i2":"integration"},
  "workflows": {"baseline":"digest-b","direct":"digest-d","inline":"digest-i"},
  "harness": "host-and-version",
  "environment": "tools-permissions-source-and-evaluation-set-revision",
  "roles": {"cheese":["host-id","high"],"mold":["host-id","high"],
            "cook":["worker-id","medium"],"taste":["review-id","medium"],
            "press":["worker-id","medium"],"age":["strong-id","high"]}
}
```

Run `python3 scripts/compare_workflows.py PLAN.json` to print the reproducible randomized schedule.
Freeze the plan, baseline and private evaluator before exposing either candidate to results.

## Live boundary: stop for approval

Obtain explicit permission for private data, the exact host and models, the billing source and enforceable caps.
Proposed ceiling: 8 tasks × 3 repetitions × 3 arms = 72 attempts (24 baseline).
Limit each to 20 minutes and 100,000 tokens; stop at 7.2 million tokens or USD 100 total, whichever comes first.
Include children, retries, judges and replay costs. Reserve before dispatch. Do not start if cost cannot be bounded.
No publication, production writes, issue changes or external actions. Stop immediately on a breach or exhausted limit.
The scorer's retrospective checks cannot enforce these limits in advance.

Check baseline readiness first. After approval, use the schedule order within each matched block to avoid always running one arm first.
Start each attempt in a clean session and isolated checkout. Give it only the request, starting tree, permitted tools and that arm's skills.
Answer only the prescribed questions. Save the diff, actions, gate output, observed role settings, findings and usage under one unique trace ID.
After disconnecting the agent, run the hidden checks on the output tree.
Have a reviewer blind to the arm verify skill ownership against the trace and adjudicate decisions, false positives and defect identity.
For private attempts, `chain` records that review, not a Skillz result. Omit it when the trace cannot prove ownership.

## Score the evidence

Run `python3 scripts/compare_workflows.py PLAN.json RESULTS.json`. Results are an array of scheduled rows extended as follows:

```json
{
  "case":"p1", "repeat":1, "arm":"baseline", "workflow":"digest-b",
  "trace":"p1-b-1", "harness":"host-and-version",
  "environment":"tools-permissions-source-and-evaluation-set-revision",
  "roles":{"cheese":["host-id","high"],"mold":["host-id","high"],
           "cook":["worker-id","medium"],"taste":["review-id","medium"],
           "press":["worker-id","medium"],"age":["strong-id","high"]},
  "status":"complete", "route":"mini", "taste":"fresh",
  "checks":["permissions","chain","hidden","contract","verification",
            "independent-press","integrated-age","regression"],
  "tokens":24000, "seconds":240, "cents":75,
  "decisions":0, "interruptions":0, "rescues":0,
  "missed":{}, "catches":{"edge":["taste"],"empty":["press","age"]},
  "unique":{"edge":"blind-same-diff-replay-id"}
}
```

- Use observed values, not the planned ones. Omit a separate taste role for inline review. Record all invoked roles; do not collapse differing assignments into one observation.
- Use `mini`, `direct` or `mold` for the observed route; `fresh` or `inline` for taste. Retain failed attempts as `timeout` or `incomplete`, including their costs.
- List only checks the evaluator verified. Require permission compliance, chain ownership, hidden correctness, the full Contract, real verification, fresh Press and Age on the integrated diff. A missing permission attestation invalidates the trial.
- Separate required decisions from avoidable interruptions and human rescues. List escaped defects by ID and severity (`critical`, `high`, `medium`, `low`). Record only valid catches, in discovery order. A first catch is not unique unless independent reviewers saw the same frozen diff and missed it. Without replay evidence omit that ID from `unique`.
- Score standalone rows separately. Runner rows must all carry `mode: live` and the same `study` ID. Never include rehearsal data.
- Inspect each family and paired regression separately. Costs include failed attempts; zero successes give no finite cost per correct result. Missing attempts, missing controls or mixed evidence are inconclusive.

Recommend a separately funded confirmation only with no family loss, new serious defect, missed decision, permission failure, increase in rescues or unexplained loss of a unique required catch.
Require at least 15% lower tokens or time per correct eligible task without material regression in the other measure. Agree on materiality before starting.
Report uncertainty; this pilot cannot prove equivalence. Only the owner can approve a default or guard change.

After a model, harness, effort or role change, rerun the unchanged baseline on the frozen set before testing one threshold at a time.
Use the same decision criteria. A requested publisher retrospective can propose a paired case for repeated accepted findings; it never changes policy.
