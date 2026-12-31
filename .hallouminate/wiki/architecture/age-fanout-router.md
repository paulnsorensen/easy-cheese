# Age fan-out router

The Age fan-out router separates review coverage from worker starts. Age and
Affinage can keep assignments inline and reuse a clean review check without
skipping changed callers. `src/easy_cheese/shared/fanout/age_route.py::route()`
validates a canonical context record and emits a versioned plan with
assignments, subject dispositions, rationale, workload effort, verification
work, and capability-degradation details. This is a clean break: the current
plan has subjects, not `lenses`, and does not restore the historical
`{n, lenses, effort, overrides_hit, rationale}` API.

## Adaptive review candidate (v5)

Treat the rules below this section as the v4 baseline or earlier history, not
as instructions for a v5 run. In v5 the parent must show that **every hunk**
is inert to omit the independent generalist on a normal diff. A file extension
or surface score cannot prove this. A spelling fix can qualify; a Markdown
change to an agent's grants does not. With one start, keep the generalist and
report unmet specialist independence. Give each material question a reader,
group overlapping questions, and allow one expansion against the same budget.

Three boundaries matter when implementing this policy:

- The first-pass packet, request and plan stay locked. Reserve the canonical
  packet path for expansion and refresh evidence on the **same** slug. A second
  slug under `.cheese` changes the first lock's inventory.
- Capture `plan_digest` at launch for each round. Require it on every non-null
  observation, even for zero starts. Never fill it from the current plan on
  resume: two snapshots can both assign `generalist`. A missing or mismatched
  digest invalidates the record. Null means unobserved.[^launch]
- A consequential dispute after expansion stays visible at its original
  severity. Require evidence and preserve it through recheck, report copies and
  selection. A floor or lock cannot make that row eligible. Old `deslop` rows
  remain readable, but new reports use the other sixteen dimensions.

Keep v4 deployed until a matched comparison measures real launches, detection,
reconciliation, false positives and total cost. A valid plan and consistent
observations do not prove a worker started.

### What did the specialist contribute?

In the Age v5 candidate, a risk flag or subject alone cannot start a specialist.
Compare the risk in the packet with the locked request. Did the parent explain
why ordinary coverage sufficed, omit a needed question, or request an independent
check? Follow the question ID to its assignment and dispatch batch. A cap can
keep work inline. A refusal before launch is not a start. Missing launch
evidence means **unknown**, not zero.[^trace]

Match the actual brief to the host launch ID and terminal result. Count a
confirmed start even if the reader failed. A checked plan cannot show what
reached the user. Compare each reader's evidence with the generalist's, then
trace what the report and visible reply kept, corrected or dropped. Repeating
the same finding corroborates it; it is not a new catch.[^trace]

For each side of a [paired case](./journey-eval-gates.md#paired-age-review-cases),
compare a fresh generalist alone with a generalist plus the specialist on the
same diff, host and model settings. Compare v5 with v4 separately. Count gains,
lost findings, false alarms and total time, tokens and cost, including retries
and incomplete attempts. Compare delivered reviews, not a workflow score that
requires the very starts the control disables.[^comparison]

_Source: candidate `age-review-plan.v5`, `skills/age/references/fan-out.md`,
`src/easy_cheese/skills/age/review_lock.py`, `skills/age/evals/reviews.md` ·
Updated: 2026-12-29 · Does not supersede the deployed policy._

## Semantic boundary

The coordinator interprets source evidence. It identifies the review scope,
changed component responsibilities, caller and trust boundaries, applicable
subjects, and semantic risk observations. It supplies those observations with
evidence. The planner does not inspect a repository, classify files, call a
host, or observe dispatch.

The planner validates and canonicalizes that record, then applies the
versioned subject policy. Identical canonical input and policy produce the
same assignment plan and rationale. Independent coordinators can still produce
different semantic input from the same diff; the planning step is deterministic,
but semantic context acquisition is not. A directory name alone is never
semantic evidence.

## Dimensions and subjects

The `/age` report has seventeen finding dimensions, the values of
`ReviewDimension` in `easy-cheese-schemas` 4.0.0
(`src/easy_cheese_schemas/contracts.py:217-234`): `correctness`, `security`,
`encapsulation`, `spec`, `complexity`, `deslop`, `assertions`, `nih`,
`efficiency`, `telemetry`, `conventions`, `altitude`, `reframe`, `tests`,
`compat`, `scope`, and `dependencies`. Each has its own rubric file,
`skills/age/references/dimension-<name>.md`. In the same directory,
`dimension-boundaries.md` owns the boundary rules, `grading.md` holds the
severity, location, and fix-cost rules, and `dimensions.md` keeps the `/age`
commands and the finding form. The four 4.0.0 rubrics are
`dimension-tests.md`, `dimension-compat.md`, `dimension-scope.md`, and
`dimension-dependencies.md`. A grading worker reads `worker.md`, `grading.md`,
`dimensions.md`, and the rubric files of its assignment, not the `/age` body. A subject may emit several
dimensions, and different subjects may surface one underlying defect; the
coordinator reconciles those overlaps.

The four 4.0.0 dimensions add no subject and do not change the subject
list. The primary rubric map
(`skills/age/references/worker.md` § Primary rubric map) gives them to existing subjects:
`tests` goes to `spec-tests`, `scope` goes to `altitude`, `compat` goes to
`caller-impact`, and `dependencies` goes to `reuse`. The `altitude` worker
receives the whole-change view (`skills/age/references/packet.md:27`), which
the `scope` rubric needs. None of the
four takes the location bump, so `LOCATION_SENSITIVE`
(`packages/easy-cheese-review/src/easy_cheese_review/severity.py`) stays unchanged.
A deterministic fact or an ast-grep hit can back a finding as evidence of kind
`static` (`EvidenceKind.STATIC`, `src/easy_cheese_schemas/contracts.py:173-179`);
it is never a finding by itself, and a review without static evidence still
covers every dimension (`skills/age/references/grading.md` § Static evidence).

The severity ladder is `blocker > high > medium > low`. Since 4.0.0 the
published `ReviewSeverity` enum
(`src/easy_cheese_schemas/contracts.py:237-241`) uses the same word
(`BLOCKER = "blocker"`); 3.0.0 said `critical`.

The planner assigns independent procedures called subjects:

1. `changed-behavior` reads changed hunks and enclosing functions, including
   inputs, state, timing, errors, language pitfalls, wrappers, silent failures,
   and telemetry coverage.
2. `removed-behavior` traces deleted guards, validation, error paths, tests,
   and invariants into the replacement.
3. `caller-impact` follows changed preconditions, return shapes, exceptions,
   ordering, callers, and callees.
4. `security` examines trust boundaries, permissions, secrets, hostile input,
   and dangerous operations.
5. `spec-tests` compares behavior with requirements and checks test coverage.
6. `reuse` looks for existing mechanisms that new code duplicates.
7. `simplification` looks for unnecessary structure, special cases,
   indirection, and generated residue.
8. `efficiency` inspects costly paths, avoidable work, copying, allocation,
   I/O, and scaling.
9. `conventions` cites the applicable written rule, source, violating code,
   and correction.
10. `altitude` names the local symptom, responsible component, better
    placement, and concrete cost.
11. `reframe` names the incidental complexity, the new model, what it
    deletes, and the behavior it preserves.

`conventions`, `altitude`, and `reframe` are the protected subjects
(`_PROTECTED_SUBJECTS`, `src/easy_cheese/shared/fanout/age_route.py:69`).

## Context input

The request record distinguishes coordinator assertions from host-derived
facts. It contains:

- `scope`: `diff` or `overall`. An overall review is system-wide and does not
  prune subjects from a diff.
- `effort`: explicit `quick`, `normal`, or `deep`; absent effort defaults to
  `normal`, never to an effort inferred from size.
- `snapshot`, `changed_paths`, and `surface_score`: the actual evidence
  identity, every changed path, and the finite non-negative workload score.
  Paths with zero workload weight remain in relevance analysis.
- `components`: changed component rows with `id`, role, and paths.
- `subjects`: one row per subject with `applicability`, targets, and evidence.
  Applicability is `yes`, `no`, or `unknown`; unknown is not exclusion.
- `risks`: evidence-backed flags with `yes`, `no`, or `unknown` state.
- `is_subagent`, `can_fan_out`, and `concurrency_limit`: the available
  execution capabilities.

The review-instructions command collects repository and explicitly named
external instruction sources for this record. The collection reports candidate
content and provenance; it does not grant authority or resolve precedence
across Claude, Codex, OMP, or other hosts. A `tests/` path does not exclude
security, and an assertion-only edit does not by itself require a security
specialist.

## Workload and subject policy

`review_surface` remains a workload measurement, not a security classifier.
The pure scorer lives at
`src/easy_cheese/shared/fanout/review_surface.py` and computes
`sum(weight * lines) + FILE_COST * sum(weight)`, with `FILE_COST = 8`.
Its current weights remain the safe default: zero for lockfiles, bytecode,
fixtures, snapshots, and vendored trees; `0.25` for README/changelog,
documentation, content, and `.hallouminate`; and `1.0` for everything else.
Unknown extensions are reviewed. Use
`python3 skills/age/scripts/age.pyz review-surface --repo . <base>...HEAD`
for a committed range, or the working diff when that is the target.

The score supplies ordinary workload allowances. It does not choose effort,
remove paths from context, or replace semantic risk evidence:

| Effort | Below 60 | 60 through 250 | Above 250 |
| --- | --- | --- | --- |
| `quick` | 1 | 1 | 1 |
| `normal` | 1 | up to 2 | up to 5 |
| `deep` | up to 3 | up to 5 | full relevant subject separation |

These are coverage allowances, not worker counts. Quick reviews fold protected
work into ordinary work. Normal reviews below 60 fold `conventions`, `altitude`
and `reframe` into the general assignment and record `protected-folded:small-band`.
Normal reviews at 60 or above and all deep reviews give each protected subject
a separate assignment. Risk and focused checks can exceed the ordinary
allowance, never an explicit worker cap.[^dispatch]

Risk flags map to procedures. Authentication, secrets, crypto, and tenant
isolation require `security`; payments, ledgers, irreversible effects,
production-destructive operations, concurrency, idempotency, ordering, and
retries require `changed-behavior`; schema migration, protocol, and public API
changes require `caller-impact`; weak integration coverage requires
`spec-tests`; removed protection requires `removed-behavior`; and hot paths
require `efficiency`. Unknown risk remains visible as uncertainty and keeps
the affected general assignment cautious.

After extracting risks and focused checks, assign any remaining optional
slots in this order: `security`, `caller-impact`, `removed-behavior`,
`spec-tests`, `efficiency`, `reuse`, `simplification`.
Deep reviews of a large surface and every `overall`
review use full relevant-subject separation. Overall scope assigns every
subject, while diff scope uses evidence-backed applicability.

### Why v3 folds protected subjects on a small surface

Manifesto tenets 7 and 11 say each split must earn its place and small work
must feel small. Under `age-review-plan.v2`, a one-line fix at the default
`normal` effort (score 12, no risks) planned four `powerful` reviewers
(`general`, `conventions`, `altitude`, `reframe`) plus a verifier. Under v3
the same request plans one reviewer. Effort is still never inferred from
size; only the protected-subject reservation reads the surface band.

The plan carries `surface_band`. `review-plan-check` requires each protected
subject to be assigned in a folded plan, and reserved independently in every
other normal or deep diff plan.

## Dispatch, verification, and degradation

In `age-review-plan.v4`, `dispatch_batches` and `inline_ids` partition the
assignments. `n` counts planned first-pass starts, not completed work. A CI
failure can raise effort without buying another reader. Only explicit deep
or overall requests dispatch the whole separation plan. Only a request for
deep effort adds a gap sweep.[^dispatch]

For other diffs, group planned checks by subject. Give unresolved risks
priority. Only a mechanical caller binding check without risk can use the
cheap tier. With no question list and no specialist needed, standalone Age
defaults to a general reader when available; Affinage keeps triage inline.
A sub-agent or a host without fan-out keeps combined coverage inline. Report
`unmet_independence` rather than claiming independent review.[^dispatch]

### When can Affinage reuse a clean review check?

Cite a completed clean check in `cleared`. Recompute `checks` with current
source, callers, dependencies and contract hashes. The key also binds the
question, policy, targets, risk and evidence. Silence or missing dependencies
do not count. The router matches keys; the coordinator must verify the
evidence and input set. Reuse a tested ast-grep rule, not old scan results.[^reuse]

### Which reviewer prompts need the severity-report mode?

Start first-pass and deep-sweep reviewer prompts with `Review mode: severity-report`.
A binding-only reader supplies evidence, not a grade. A reviewer who cannot
show safety or name a failure or design cost returns an open question.
Report its location and missing evidence as not verified under `## Confidence`.
Do not send it to verification or reuse it as a clean check. A concrete
failure remains a finding even when a sibling file has the same defect.[^questions]

### What happens after the plan?

Carry `budget.limit` and actual `spent` across phases and resumes. Reserve
before each start, including verification and gap work. Concurrency only
limits a batch. Merge duplicate claims before requesting independent checks.
Save the request, plan, instructions and packet **before** `review-lock`.
After the lock succeeds, dispatch, then pipe the plan and actual observations
to `review-plan-check` before the report writer. No separate receipt: adding
one changes locked evidence. The check cannot authenticate events. Record a
message mismatch without repeating work. Stop on source drift or changed
non-packet evidence. Refresh only for a newly added packet for this slug.[^lock]

## Runtime and CLI

`age_route.py` is pure. The JSON-in/JSON-out wrapper is the sibling module
`src/easy_cheese/shared/fanout/age_route_cli.py`, and `commands.py` registers
it as `age-route`. Invoke the packaged command:

```text
python3 skills/age/scripts/age.pyz age-route [request.json]
```

The wrapper reads an optional JSON path or stdin. The source path is a source
location, not a standalone script contract; its package-relative import
expects the bundled package environment. The build stages the package and its
shared dependencies together. Do not document the obsolete `src/fanout/*`
paths or the former flat-helper staging model.

The `git diff --numstat -z` revision-ordering gotcha remains relevant:
`git diff --numstat -z --no-renames -- HEAD~1 HEAD` treats the revisions as
pathspecs and can return zero rows with exit 0. Use
`git diff --numstat -z --no-renames <revs> --`, matching Git's
`git diff [<commit>…] [--] [<path>…]` grammar. Reject leading-dash diff
arguments before constructing the command.

## Related decisions

- [ADR-001](../adr/deterministic-fanout-sizing-001.md) — historical
  risk-promotion policy, superseded for current Age subject planning.
- [ADR-002](../adr/deterministic-fanout-sizing-002.md) — historical weight
  decision; its workload scoring remains the basis for current allowances.
- [ADR-003](../adr/deterministic-fanout-sizing-003.md) — historical
  no-classifier boundary, qualified for the current semantic input boundary.
- [ADR-004](../adr/deterministic-fanout-sizing-004.md) — historical curd
  workload-estimate decision, not the current Age subject policy.
- [../fanout-engine-entities.md](../fanout-engine-entities.md) — related
  fan-out entities and validation boundaries.

[^dispatch]: `src/easy_cheese/shared/fanout/age_route.py:634-707,742-807,864-889`.
[^reuse]: `src/easy_cheese/shared/fanout/age_route.py:443-502`; `skills/age/references/fan-out.md` § Questions and prior evidence.
[^lock]: `skills/age/SKILL.md:101-138`; `skills/age/references/packet.md:41-58`; `skills/age/references/fan-out.md` § Output and dispatch observations.

[^questions]: `skills/age/references/fan-out.md:142-148,168-170`; `skills/age/references/worker.md:8-10,63-68`; `skills/age/references/grading.md:105`.

_Source: Age reviewer evidence rules (e8c02c1c4e6af382) · Updated: 2026-12-29._

_Source: `age-review-plan.v4` (ea4f861a1c671df3) · Updated: 2026-12-29 · Supersedes: v3 dispatch by assignment count._

_Source: `src/easy_cheese/shared/fanout/age_route.py`,
`src/easy_cheese/shared/fanout/review_surface.py`,
`skills/age/references/fan-out.md`, and approved spec
`age-contextual-review-parity`; updated for the contextual policy._

_Source: `/age` rubric split into `dimension-<name>.md` files and the `worker.md` entry file (branch `refactor/age-rubric-split`) · Updated: 2026-12-27 · Supersedes: the single-file rubric in `dimensions.md` and the primary rubric map in `packet.md`_

_Source: policy `age-review-plan.v3` (`src/easy_cheese/shared/fanout/age_route.py`, task `age-affinage-manifesto-alignment`) · Updated: 2026-11-28 · Supersedes: the v2 rule that normal effort always reserves protected reviewers, and the ten-subject list_

_Source: easy-cheese-schemas 4.0.0 review vocabulary (curd `ec-schema-v4` of spec `affineur-ast-grep-evidence`, ingest hash 4ff8c4581c96fd93) · Updated: 2026-11-15 · Supersedes: the twelve-dimension list and the `critical` severity word_

_Source: deployment reference correction for [PR #729](https://github.com/paulnsorensen/easy-cheese/pull/729) · Updated: 2026-09-28 · Supersedes: extensionless launcher references from the initial Wedge proposal._

[^launch]: src/easy_cheese/shared/fanout/age_route.py:780-795; skills/age/references/fan-out.md:94.

[^trace]: `skills/age/references/fan-out.md:66-89,99-108,119-145`; `skills/age/evals/journeys.md:111-117,125-127`.
[^comparison]: `skills/age/evals/reviews.md:97-137`; `skills/age/evals/journeys.json:2180-2192`.

_Source: Age v5 candidate comparison at `4603946be` (8f9d501503bafcf9) · Updated: 2026-12-31 · Does not supersede the deployed policy._
