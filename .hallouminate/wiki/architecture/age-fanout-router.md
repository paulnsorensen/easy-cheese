# Age fan-out router

The implemented `/age` router is a contextual planner, not the old
dimension-lens scorer. `src/easy_cheese/shared/fanout/age_route.py::route()`
validates a canonical context record and emits a versioned plan with
assignments, subject dispositions, rationale, workload effort, verification
work, and capability-degradation details. This is a clean break: the current
plan has subjects, not `lenses`, and does not restore the historical
`{n, lenses, effort, overrides_hit, rationale}` API.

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
`dimension-dependencies.md`. A dispatched worker reads `worker.md`, `grading.md`,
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

These are allowances, not quotas. Quick mode combines ordinary work with the
protected subjects instead of reserving them independently. Under policy
`age-review-plan.v3`, normal effort on a small surface (score below 60) also
folds `conventions`, `altitude`, and `reframe` into the general reviewer. The
plan still assigns all three, even one marked not applicable, and records
`protected-folded:small-band`. Normal effort on a medium or large surface,
and deep effort at every size, reserve a separate reviewer for each protected
subject. A mandatory risk specialist is a protected addition and
may exceed the ordinary allowance; the plan records that reason and gives the
risk assignment high worker effort.

Risk flags map to procedures. Authentication, secrets, crypto, and tenant
isolation require `security`; payments, ledgers, irreversible effects,
production-destructive operations, concurrency, idempotency, ordering, and
retries require `changed-behavior`; schema migration, protocol, and public API
changes require `caller-impact`; weak integration coverage requires
`spec-tests`; removed protection requires `removed-behavior`; and hot paths
require `efficiency`. Unknown risk remains visible as uncertainty and keeps
the affected general assignment cautious.

Optional specialists are extracted in this priority order:
`security`, `caller-impact`, `removed-behavior`, `spec-tests`, `efficiency`,
`reuse`, `simplification`. Outside full separation,
`changed-behavior` stays in the general assignment rather than becoming an
optional specialist. Deep reviews of a large surface and every `overall`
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

The plan records desired assignments before host restrictions and actual
assignments after them. If the invocation is a sub-agent or the host cannot
fan out, independent assignments collapse into one combined assignment with a
`degraded_reason`; the plan retains `desired_assignments` and
`desired_n`. It must never claim that protected subjects received independent
review when the host could not provide it.

The plan records dispatch batches and candidate verification batches. The
coordinator reconciles findings by underlying defect, not only by file and
line. Quick and normal reviews have no gap sweep. Deep review runs a fresh
gap sweep after verification and verifies any new candidates.
Persist the complete route output at `.cheese/age/<slug>-plan.json`. The
resolution record carries the plan path, policy version, input digest, planned
assignments, and observed dispatch. Keep observed dispatch separate from the
planner's desired assignments.

`review-plan-check` compares reported assignment IDs and one-message/batch
shape with the plan. It is a consistency check, not an authentication
mechanism: `verified` and `authenticated` remain false even for a
host-reported observation. A null observation is `unobserved`; a reported
observation remains unverified. Mismatches require reconciliation or an
explicitly incomplete review, never a success claim.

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

_Source: `src/easy_cheese/shared/fanout/age_route.py`,
`src/easy_cheese/shared/fanout/review_surface.py`,
`skills/age/references/fan-out.md`, and approved spec
`age-contextual-review-parity`; updated for the contextual policy._

_Source: `/age` rubric split into `dimension-<name>.md` files and the `worker.md` entry file (branch `refactor/age-rubric-split`) · Updated: 2026-12-27 · Supersedes: the single-file rubric in `dimensions.md` and the primary rubric map in `packet.md`_

_Source: policy `age-review-plan.v3` (`src/easy_cheese/shared/fanout/age_route.py`, task `age-affinage-manifesto-alignment`) · Updated: 2026-11-28 · Supersedes: the v2 rule that normal effort always reserves protected reviewers, and the ten-subject list_

_Source: easy-cheese-schemas 4.0.0 review vocabulary (curd `ec-schema-v4` of spec `affineur-ast-grep-evidence`, ingest hash 4ff8c4581c96fd93) · Updated: 2026-11-15 · Supersedes: the twelve-dimension list and the `critical` severity word_

_Source: deployment reference correction for [PR #729](https://github.com/paulnsorensen/easy-cheese/pull/729) · Updated: 2026-09-28 · Supersedes: extensionless launcher references from the initial Wedge proposal._