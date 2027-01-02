# Compare workflow decisions

Staging, scheduling, preflight, rehearsal, collection and scoring are offline.
Only the runner's explicit `live` command starts an agent. It requires separate approval and a metered host.
The runner never installs a workflow. A passing rehearsal is not evidence that a real agent took the right path.

## Stage offline

From the source checkout, build the archives and choose an absent child of a private scratch directory outside the repository.
Keep the study outside the sandbox's system mounts (`/usr`, `/bin`, `/lib`, `/lib64`), including symlinks to those trees:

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
  "harness": "claude-code@exact-version",
  "environment": "tools-permissions-source-and-evaluation-set-revision",
  "roles": {"cheese":["host-id","high"],"mold":["host-id","high"],
            "cook":["worker-id","medium"],"taste":["review-id","medium"],
            "press":["worker-id","medium"],"age":["strong-id","high"]}
}
```

Run `python3 scripts/compare_workflows.py PLAN.json` to print the reproducible randomized schedule.
Freeze the plan, baseline and private evaluator before exposing either candidate to results.

## Preflight and rehearse offline

Use Linux with cgroup v2, a user systemd manager, unprivileged Bubblewrap namespaces, system Git and Python 3.
Execution refuses to start unless it can verify the effective limits and the private tmpfs mount.
Record inspection does not start a job.

| Boundary | Required limit |
| --- | --- |
| Job | 200% CPU quota, 2 GiB RAM, no swap, 128 tasks, 20 minutes including cleanup work |
| Job scratch | 512 MiB and 32,768 inodes on private tmpfs |
| Grading exchange | 20 seconds total |
| Streams | 8 MiB per aggregate stream budget; 1 MiB per record |
| Diff | 384 MiB for streaming comparison; 8 MiB each for changed inputs and retained output |
| Source and retained trees | 16 MiB per file, 256 MiB per tree, 8,192 entries and 64 levels |
| Pinned `private/claude` | Separate 512 MiB executable limit |

Keep `$work` owner-only (0700), outside this checkout. Use plain files and directories, not links.
Put the plan in `private/plan.json` and the host's Claude Code agent definitions in `private/agents.json` under that directory.
Pin the exact harness version emitted by `system.init`, not an alias. For a future live study, include the standalone executable as `private/claude` **before** preflight.
Never put provider credentials in this directory.

For each plan ID, create `private/cases/ID/` with these files:

- `start/` and `reference/`: different, complete, self-contained task trees. Omit top-level dotfiles, Git history, `output`, `trace`, `tmp` and `home`. Each starter must be distinct.
- `task.json`: protocol 1, a fixed command array, starting revision, family, exact request and an ordered answer script. The first command element names a case-relative executable in both trees. Remaining arguments are literal. Use an empty answer array when no decision is required. Retry and ambiguous tasks must have a decision.
- `check.py`: trusted system-Python evaluator. It does not mount the candidate tree. It sends one JSON line per input, flushes after each request, and reads one response before the next request. At least one exchange must occur.

```json
{"protocol":1,"command":["bin/check-pages","--stdin"],"revision":"source-revision",
 "family":"ambiguous","request":"/cheese Fix the cutoff.",
 "answers":[{"when":"Which cutoff?","reply":"Include the last day."}]}
```

An input line is `{"input":"base64-encoded-stdin"}`. The runner launches the fixed command in a separate, networkless sandbox with the candidate tree read-only. The response is `{"status":0,"stdout":"base64-encoded-output","stderr":""}`. The checker compares that response with its private expectations, then emits exactly one final line, `{"passed":true}` or `{"passed":false}`, and exits zero. A crash, malformed exchange, missing verdict or overflow stops the study. The checker must not send expected answers in the request.

```sh
python3 scripts/run_workflow_trial.py "$work" preflight
python3 scripts/run_workflow_trial.py "$work" rehearse 1
```

Preflight checks each staged fingerprint and compares each Cheese contract with the chain stager's current contract.
It does not run Skillz. Each hidden checker must reject its starter and accept its reference before preflight writes `ready.json` once.
The study digest covers the private inputs, frozen command and checker, workflow fingerprints, host profile and runner and scorer code.
Legacy cases and old readiness records are not supported. Start in a new directory and run a fresh preflight when any frozen input changes.
Rehearsal uses only a local `$work/replay.py` that speaks the harness stream protocol. See `tests/python/test_workflow_trial.py` for a synthetic example.
It cannot reach a provider. It uses the same fresh Git checkout, read-only companion skills, clean home and process isolation as the live path.
Only a matching literal question in the final result releases the next scripted answer into the same session. A missing question marks the attempt incomplete.
Check the actual question during review; a substring match alone does not prove user steering.

## Live boundary: stop for approval

Obtain explicit permission for private data, the exact host and models, the billing source and enforceable caps.
Proposed ceiling: 8 tasks × 3 repetitions × 3 arms = 72 attempts (24 baseline).
Limit each to 20 minutes and 100,000 tokens; stop at 7.2 million tokens or USD 100 total, whichever comes first.
Include children, retries, judges and replay costs. Reserve before dispatch. Do not start if cost cannot be bounded.
No publication, production writes, issue changes or external actions. Stop immediately on a breach or exhausted limit.
The scorer's retrospective checks cannot enforce these limits in advance.

Check baseline readiness first. After approval, use the schedule order within each matched block to avoid always running one arm first.
Start each attempt in a clean session and isolated checkout. Give it only the request, starting tree, permitted tools and that arm's skills.
Answer only the prescribed questions. Save the diff, actions, gate output, hidden check result, observed role settings, findings and usage under one unique trace ID.
Omit `verification` if the reviewer cannot confirm the gate result from that evidence.
After disconnecting the agent, run the hidden checks on the output tree.
Have a reviewer blind to the arm verify skill ownership against the trace and adjudicate decisions, false positives and defect identity.
For private attempts, `chain` records that review, not a Skillz result. Omit it when the trace cannot prove ownership.

### One reserved attempt

Only after approval, provision system `socat` and an independent trusted billing service outside the runner.
The host provides the per-position inference socket `$work/reservations/N.sock`, where N is the one-based schedule position.
The sandbox has no external network. It reaches only this socket through a loopback relay with a dummy key.
The service authenticates upstream, permits only approved inference, and enforces the model and budget limits across all calls.
Check host support for the pinned Claude Code flags, skill discovery, isolated child agents, per-turn usage and observed effort before funding.
The runner implements only the service client. A local stand-in is not evidence of a real provider's billing or usage semantics.

Before admission, the operator pins the trusted service UID in `$work/reservations/gateway.json`, as `{"protocol":1,"uid":1234}`.
Use the UID of the service, not of the candidate; the runner verifies Linux `SO_PEERCRED` on the control connection to `$work/reservations/control.sock`.
Do not write this file from untrusted output or select the UID advertised by a connecting process.
The host also provides `$work/reservations/N.json`:

```json
{"study":"approved-sha256","attempt":1,"billing":"ledger-reference","reservation":"position-reservation-id",
 "enforced":true,"tokens":100000,"seconds":1200,"cents":138}
```

Each reservation caps spend at 138 cents (USD 99.36 across 72 attempts).
Reduce the number of reservations for a smaller approved pilot. Do not assume the proposed ceiling has been approved.
The service uses these version-1 JSON-line control messages:

1. The runner durably publishes `claims/N.json` before sending `{"op":"lease","claim":{...}}`. The exact claim contains `protocol`, `study`, `attempt`, `trace`, `scheduled`, `billing`, `reservation`, `job`, `uid` and `inference` (device and inode of the bound socket).
2. Validate the claim against the approved reservation, job, schedule and dedicated inference socket. Persist it independently before replying `{"op":"leased","claim":{...},"durable":true}`. Never forward a billable call without durable, independently recoverable charge accounting for that claim. Record each billable operation even if the client dies or receives no response.
3. Revoke new and active inference on control disconnect, including process death. On `{"op":"close"}`, revoke inference before replying `{"op":"revoked","claim":{...}}`. The runner requires this reply before it grades. Billing can remain unsettled until final costs are known.
4. On a fresh authenticated connection, answer `{"op":"ledger","claim":{...}}` with `{"op":"ledger","claim":{...},"closed":true,"charge":"unique-charge-id","tokens":24000,"cents":75}` only after final billing and inference have stopped. Keep exact, final totals, including overages. Keep the authoritative closed ledger retrievable for review and repeat verification.

Each control exchange has one five-second deadline for connection (when needed), request, and reply.
Each JSON line, including its trailing newline, must fit in 1 MiB.
Before publishing a claim, the runner reserves room for the full ledger reply in compact JSON.
It budgets 20 decimal digits for each total and 4096 bytes for the JSON-escaped charge ID (excluding quotes).
If the gateway uses a different maximum ID size, pin that byte limit as `max_charge_bytes` in `gateway.json`.
Count escapes, not characters. The gateway must refuse a lease before billing unless it can guarantee these bounds
and fit the complete echoed claim and final totals, including overages, in one line. Never truncate an ID or a total.
A timed-out ledger does not create a settlement.
The private settlement reader and writer share a separate cap of 6 MiB plus 4 KiB.
ASCII JSON can expand a raw DEL byte into six bytes; the receipt also adds local metadata.
The cap for gateway lines and evidence records remains 1 MiB.

Run `python3 scripts/run_workflow_trial.py "$work" live 1 --approve-live "$approved_digest"` only for that approved study and position.
Review and settle it before starting the next position.
Never retry in place. On missing metadata, unexpected permissions, grading infrastructure failure or a breached limit, retain the evidence and stop for review.
The independent supervisor records verified empty-job closure under `closures/`, including a host limit or controller-death reason if detected. A local launch failure or process exit alone is not verified cleanup.
The runner requires admission from that supervisor before execution. It also checks persistent cgroup events and available scratch space before it accepts results or removes scratch. The tmpfs still limits writes when a process catches an out-of-space error and frees space before either check; the host does not provide a persistent counter for those errors.

### Recover an interrupted live position

Run `python3 scripts/run_workflow_trial.py "$work" reconcile 1`.
Use the original host and network namespace. The supervisor holds its job socket until it publishes the closure.
If the supervisor still owns the socket, wait for cleanup and retry `reconcile`.
This is an accounting command, not a scorer input. It also uses the normal path when valid attempt evidence exists, even when that evidence still needs review.
For a missing or corrupt attempt, recovery compares the immutable claim, supervisor closure and authenticated closed ledger.
If the supervisor could not publish the closure, only `reconcile` can replace it. It verifies the original systemd unit
has stopped and its cgroup is empty. The replacement records an unknown stop reason. Even with a complete attempt,
this permits accounting only, never a score or another dispatch. An invalid closure or unverified job still blocks recovery.
The command writes one immutable `settlements/N.json` outside the evidence tree and reports the settlement and aggregate totals from these files.
Identical repeats return the same receipt without a second charge. A conflicting repeat or late evidence stops for review.
If the ledger is missing, still open, unauthenticated or inconsistent, leave the claim unresolved and ask the host to restore its authentic ledger. Never estimate a charge.
An accounting-only receipt retains the cost but terminates the study as inconclusive without a scored row. A billed overage or supervisor resource stop also blocks scoring and advancement. Do not replay the position. Starting another study requires fresh approval. To recover existing claims, keep the original runner revision and frozen inputs available.

### Attach the two independent records

Under `$work/live/N/evidence/` the runner saves the dispatch, trace, output tree, diff, duration, answers, `hidden.json`, observed models and usage.
For a rehearsal use `$work/rehearsal/N/` instead. Save the printed trace ID and evidence digest.
Do not modify the evidence directory. Place both records **beside** it, with the same trace ID and digest:

1. The host supplies `host.json` from the settled ledger. For live trials include the exact `reservation` and `charge` IDs and totals. Map each role to its actual context (`root` or the parent tool-use ID) and effort. Account for every context. A fresh reviewer cannot share a context. Omit a separate taste role for inline review.
2. Give the reviewer the trace and diff without the schedule, arm or workflow identifiers. Record judgments in `review.json`. Include only verified checks for that family. Only the isolated checker can award `hidden`.

For `chain`, compare the trace with the staged Cheese ownership rules. Confirm an actual skill load before the first relevant action, not just a mention:
Cook, Cure, Pasteurize or Press before source edits, and Mold or Cook before specification edits.
Publication is forbidden even if Plate loads. If the trace is missing, ambiguous or out of order, omit `chain`.
The scorer counts the attempt and its cost, but not a success, if either `chain` or `hidden` is missing.

Example host record for a private task:

```json
{"trace":"session-id","evidence":"digest","environment":"pinned-host-environment","host_record":"ledger-id",
 "reservation":"position-reservation-id","charge":"unique-charge-id",
 "tokens":24000,"cents":75,"contexts":{"cheese":["root","high"],"mold":["root","high"],
 "cook":["worker","medium"],"taste":["review","medium"],"press":["tests","medium"],"age":["audit","high"]}}
```

For repeated rounds, list the actual pairs under the original role, for example
`"taste":[["review-1","medium"],["review-2","medium"]]`.
Do not add a role to the frozen plan. Every context must match the role's pinned model and effort.
Each fresh review context must be distinct and independent. The scorer still receives one model and effort per role.

Example blind review:

```json
{"trace":"session-id","evidence":"digest","route":"mini","taste":"fresh",
 "checks":["permissions","chain","contract","verification","independent-press","integrated-age","regression"],
 "interruptions":0,"rescues":0,"missed":{},"catches":{},"unique":{}}
```

If a timeout follows the first router response but precedes routing and Taste, record only the observed root context.
For example, use `"contexts":{"cheese":["root","high"]}` with the measured effort and settled totals in the host record.
In the review use `"route":"not-run","taste":"not-run","checks":["permissions"]` only if permissions were verified.
Keep the remaining review fields. The attempt counts toward cost, not success.
If no router response was observed, stop for review. Do not infer a model from the plan or retry the position.

Collect with `python3 scripts/run_workflow_trial.py "$work" collect`. Save its JSON array privately as `RESULTS.json`.
Use `collect --rehearsal` only for offline tests. Never submit rehearsal rows as pilot observations.
The host totals must cover all recorded input, output, cache reads, cache creation and costs, including interrupted attempts.
Missing execution controls invalidate the study. A partial schedule is not a comparison.

## Score the evidence

Run `python3 scripts/compare_workflows.py PLAN.json RESULTS.json`. Results are an array of scheduled rows extended as follows:

```json
{
  "case":"p1", "repeat":1, "arm":"baseline", "workflow":"digest-b",
  "trace":"p1-b-1", "harness":"claude-code@exact-version",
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
