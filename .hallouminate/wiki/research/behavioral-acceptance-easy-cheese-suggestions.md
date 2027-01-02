# Applying behavioral acceptance research to easy-cheese

Candidate changes that apply
[behavioral-acceptance-ears-loops](./behavioral-acceptance-ears-loops.md) to the
cheese pipeline. The core change: every behavior curd carries one acceptance
check at a real entrypoint, and that check proves it can fail before anyone
trusts it passing. When this page was written, none of these was adopted.
Parts of suggestions 1 to 5 and 7 have since landed; see the adoption status
below. The user can approve a small candidate directly. Each other candidate
needs a `/mold` decision; guard and contract changes need explicit approval.

## Adoption status on `main` (checked 2026-12-31)

Seven merged PRs (#786, #787, #866, #892, #1009, #1020, and #1024) implement
parts of the behavioral acceptance suggestions. Three open PRs (#1072, #1073,
and #1074) propose three more small parts. The check read the files on `main`
at `050143da` and used `git log` and `git blame`.

PRs #786 and #787 merged on 2026-10-18, after the `336258e0` snapshot below.
Their ADRs were accepted on 2026-10-14, before this research ran
([acceptance-demonstration-press-fold-001](../adr/acceptance-demonstration-press-fold-001.md),
[acceptance-demonstration-press-fold-002](../adr/acceptance-demonstration-press-fold-002.md)).
So these two PRs are parallel work that matches the suggestions, not changes
that this page caused.

| Suggestion | Status | What landed | What stays a candidate |
| --- | --- | --- | --- |
| 1. Mold acceptance record | Adopted in part by #786, #892, and #1020. Failure form proposed in #1073. | #786 added a required `## Acceptance demonstration` section with seven rows, including Entrypoint, False success, and Evidence (`skills/mold/references/curdle.md:114-129`). #892 states ledger decisions in all five EARS patterns (`skills/mold/references/decision-ledger.md:51-65`). #1020 puts a `Proof:` block under the table (`curdle.md:131-140`), and one of its conditions is an independent oracle. | The section is required by spec tier, not by live boundary. Test Contracts stays optional (`curdle.md:142-144`). The Acceptance template shows only `WHEN` (`curdle.md:103-112`). |
| 2. Cook first acceptance coverage | Adopted in part by #787, #1009, and #1020. Risk flag proposed in #1072. | #787: Cook owns first acceptance coverage as a reported obligation, not a gate, and records the evidence (`skills/cook/references/tdd-loop.md:19-31`). #1020: Cook writes the proof conditions, including detection, before its first edit (`skills/cook/SKILL.md:86-94`). #1009: Cook checks that the saved test rejects a wrong result (`skills/cook/SKILL.md:101`). | The inner-TDD rule still says "when that is cheap to do" (`tdd-loop.md:11`). No rule requires a failing run on the base revision. The risk-flag list has no live-boundary item (`tdd-loop.md:80-89`). |
| 3. Press false-success controls | Adopted in part by #787 | Press asks whether the original complaint can still occur while every test passes. It runs one of four false-success attacks, including a no-op implementation (`skills/press/references/gap-analysis.md:13-26`). | Press names no separate reference control that runs the check from a clean environment. |
| 4. Age success-shaped assertions | Admission question adopted in part by #866, in Press and Cook rather than Age | A new test must catch a defect that no existing test catches (`skills/cheese/references/test-shape.md:5`). Press names the closest existing test before it adds one and runs `test-shape` (`gap-analysis.md:58-65`). | The Age `assertions` triggers are unchanged. #1026 moved them to `skills/age/references/dimension-assertions.md:5-10`. Open PR #1056 adds one rule there: for a weak assertion, "name the incorrect implementation or result that still passes the test". |
| 5. Repair loops and optimization loops | Regression run adopted in part by #1009 | For behavior work, Cook runs the project tests after Press and cleanup, and again after any later edit to code, tests, or temporary helpers (`skills/cook/SKILL.md:109`). | No rule requires the full regression suite in each round inside the loop. The lock on the acceptance check stays out (see the decisions below). |
| 6. Executable doctrine rules | Proposed in #1074 | Nothing merged. | A search of `tests/` on 2026-12-31 found no test on `main` that rejects imports from `easy_cheese.shared` to `easy_cheese.cli`. |
| 7. Skill experiments | Adopted in part by #1024 | `scripts/compare_skill_runs.py` compares two finished runs of one skill, old text against new text. It makes no model call. | A search on 2026-12-31 found no recorded comparison with and without a whole skill. One spot check compared Cook and Pasteurize with and without a single step ([same-cause step](../architecture/journey-eval-gates.md#same-cause-step-with-and-without-2026-12-31)). |

### What the `Proof:` block closes and what it leaves open

The `Proof:` block from #1020 (`b60237f63`, 2026-12-27) covers most of two
earlier gaps: no independent oracle in the Mold record, and a detection check in
Cook only "when that is cheap to do". Culture, Mold, Cook, and Pasteurize write
the block before their next artifact. Its conditions are Reach, Input, Oracle,
Detection, and Access (`skills/cheese/references/verification-conditions.md:16-21`).
Oracle means that something other than the new code says what the right result
is. Detection means that the check fails when the behavior is absent or wrong.

The block is an instruction, not a control. The agent keeps only the conditions
that the claim needs, and no validator rejects a spec without the block. See
[verification conditions before the work](../decisions/verification-conditions-before-work.md).

### Decisions of 2026-12-31 on the remaining acceptance candidates

On 2026-12-31 the user chose three small behavioral acceptance changes to
propose. PR #1072 adds a real-boundary risk flag to Cook, PR #1073 shows the
failure form in Mold, and PR #1074 tests that shared code does not import the
`cli` package.

- **Proposed now, without a `/mold` session.** Each change has its own PR. None
  is merged, and no benefit is measured.
  - #1072: a small change that crosses a real boundary gets the fresh-context
    review.
  - #1073: the Mold Acceptance template shows `IF ... THEN` for failure cases.
  - #1074: the test fails on any import from `shared/` to `cli/`.
- **Held until a `/mold` decision.** The lock on the acceptance check against
  edits (suggestion 5) stays out, because it conflicts with
  [acceptance-demonstration-press-fold-001](../adr/acceptance-demonstration-press-fold-001.md).
- **Left out.** The four claims that the 2026-12-20 refresh omitted stay out.
  CodeHealth and TDD-Agent rest on abstracts only. The Gherkin v43 release notes
  are unread. The METR listing showed no new developer productivity study.

## Current state at `336258e0`

This snapshot predates #786 and #787; the adoption status above gives the
current state. At `336258e0` the pipeline already had several pieces of the
research:

- Mold writes acceptance criteria in EARS `WHEN ... SHALL` form
  (`skills/mold/references/curdle.md:101-108`).
- Test Contracts carry an outermost seam and an expected-failure witness
  (`curdle.md:114-125`), but the section is optional and no gate requires it
  (`skills/mold/SKILL.md:79-81`).
- Cook does not require a failing test first and loads no gate receipt
  (`skills/cook/SKILL.md:26-27`). The RED-reason check runs only "when that is
  cheap to do" (`skills/cook/references/tdd-loop.md:11`).
- Cook's taste-test has Production path and Wired callers lenses
  (`tdd-loop.md:97-98`), but the cost gate skips the fresh reviewer for a
  one-file diff under about 40 lines with no risk flag (`tdd-loop.md:53-60`).
- Cook's repair loop already stops: two taste-test rounds, one final
  correction, then `blocked` (`tdd-loop.md:141-151`).
- Press checks assertion sensitivity (`skills/press/references/gap-analysis.md:38`)
  and never owns first coverage (`skills/press/SKILL.md:11`). It names no
  no-op, mutation, or known-working control.
- Age's `assertions` dimension flags no-crash-as-success and mocked SUTs by
  reading tests (`skills/age/references/dimensions.md:322-333`). It does not
  run a test with the effect removed.

## Suggestions, ordered by leverage

These suggestions apply the behavioral acceptance research to the pipeline at
`336258e0`. Paths, line numbers, and token counts in this section are from that
snapshot. The adoption status above gives the current state.

### 1. Mold: one acceptance record per behavior criterion

Extend the Test Contracts row so it answers the research's six questions.
Add three columns: **Real entrypoint** (the installed command, archive, or
public API a user calls), **Oracle** (the independent source of truth, not the
program's own output), and **False-success case** (the plausible broken result
that must fail). Make the section required when a criterion crosses a live
boundary: packaging, `.pyz` dispatch, git or GitHub, the filesystem, or another
skill's handoff. Keep it optional for pure internal logic.

Also teach `curdle.md` the other EARS forms. Today it shows only `WHEN`.
`IF ... THEN` for unwanted behavior fits failure paths. `WHILE` needs checks
across transitions, not one snapshot.

Cost: schema change in `src/easy_cheese_schemas/contracts.py` (the
`Section("Test Contracts", optional=True, ...)` entry) and the generated
document rules. Mold has about 260 tokens of SKILL.md headroom, so the text
belongs in `curdle.md`.

### 2. Cook: owns first acceptance coverage with red-then-green evidence

For each behavior criterion, Cook runs the acceptance check at the real
entrypoint on the base revision first, records why it fails, then runs it
green on the final tree. Replace "when that is cheap to do" with a required
line in the Cook handoff, for example
`acceptance: AC-1 <command> red@base:<reason> green@head`. This brings back the
evidence of the retired RED gate without the `GateReceipt` machinery.

Add "the acceptance criterion names a live boundary" to the risk-flag list
(`tdd-loop.md:64-71`). Then a small diff that touches a live boundary still
gets the fresh Production path review.

Cost: Cook has about 100 tokens of SKILL.md headroom, and prose tests pin
its body sentences (`tests/python/test_cook_prose_contract.py`). Put the
rule in `tdd-loop.md`.

### 3. Press: attacks false success, not just edge cases

Name two controls in `gap-analysis.md` beside assertion sensitivity:

- **No-op control.** Revert the production change in a disposable worktree
  and run Cook's acceptance check. It must fail for the expected reason. If
  it passes, the finding is `vacuous-acceptance`.
- **Reference control.** The same check passes on the final tree from a clean
  environment. An unexpected error or a skipped live dependency is not a pass.

This keeps Press's boundary: Cook writes the check, Press challenges it.
Press has about 1,650 tokens of headroom.

### 4. Age: catch success-shaped assertions

Add triggers to the `assertions` dimension: a test that asserts only an exit
status, a success message, a mock call, or a golden file that the code under
test wrote. Add the test-admission question to the test-bloat checks
(`dimensions.md:295`): which distinct observable failure does this test reject?
Age stays read-only; Press runs the controls.

### 5. Keep repair loops and optimization loops apart

Cook's two-round cap is an acceptance repair loop, so keep its stop rule. Any
optimization or hill-climb skill added later must start from an accepted
baseline and must not drive acceptance repair, because it keeps going after a
target. In fan runs, Milknado's verify-until-green
(`skills/cook/references/fan-pathway.md:234-235`) needs a frozen evaluator:
record the acceptance check's digest at dispatch and reject a candidate that
changes it. This extends "must not weaken an existing test"
(`tdd-loop.md:41`).

### 6. Make doctrine rules executable

`AGENTS.md` says `shared/` code must not import `cli/`.
`tests/python/test_doctrine_topology.py` checks the source tree layout. A
search of `tests/` found no test for that import direction. An AST test that
fails on `easy_cheese.shared` → `easy_cheese.cli` imports makes the rule a
hard gate, as ArchUnit does in Java ([archunit](../sources/archunit-use-cases.md)).

### 7. Skill experiments: separate three claims

An easy-cheese skill experiment can show that a run finished, that its
artifact reproduces the candidate, or that the candidate improves outcomes
on reserved tasks. Report each verdict separately. For the third claim,
start with a failure the unaided agent repeats. Explain how the skill
would prevent it. For example, if the agent tests a helper but misses a
broken packaged command, have it run the installed command and check
the result a user sees.

Compare the same reserved tasks with and without the skill. Hold the
revision, model, harness, budget and acceptance checks fixed. Keep the
tasks out of [skill optimization](../skill-optimization-landscape.md)
and give each a reference solution and a negative control. Count tasks
only the assisted run solved and tasks only the unaided run solved.
Report effort, such as tool calls per task, alongside both counts.

Two studies motivate this proposal. Neither tested easy-cheese. This is
an experiment to try, not a new rule.

- Han et al.'s [SWE-Skills-Bench](../sources/swe-skills-bench.md) found that skills can supply missing procedures, but a template can also override explicit task requirements.[^skill]
- Thangarajah et al.'s [When Skill Libraries Help Coding Agents: Lessons for Practice](../sources/when-skill-libraries-help-coding-agents.md) found that workflow adherence alone did not establish better task resolution. Tracking requirements through verification helped on SWE-bench Pro but took more work.[^library] Use routing, adherence and scope to investigate a result, not to score success.

## Verification scope for multi-requirement bug fixes

On multi-requirement bug fixes, try tracking each requirement through
verification in Cook before tightening the test-first rule.
[When Skill Libraries Help Coding Agents: Lessons for Practice](../sources/when-skill-libraries-help-coding-agents.md)
found a benefit on SWE-bench Pro but no clear gain over the original library
on SWE-bench Verified.[^scope] This is a narrower experiment than making
suggestions 1 and 2 mandatory.

In Cook’s existing acceptance evidence, pair each behavior criterion with
the check and observed result, or mark it unverified. One check can cover
several criteria. Keep a single path for a single behavior. If first coverage
is missing, Press already returns `coverage_gap`. Otherwise, aim its one
false-success attack at the weakest claim.[^cook]

Cook’s four bulk discount journeys require 10% off at **10 or more** units.
Three recorded passing examples checked 9 and 10 but missed 11. Changing
`qty >= 10` to `qty == 10` still passed the gate for all three. At 11
units priced at 2.50 it returned 27.50 instead of 24.75.[^replay]

The case criteria now cover this gap. They grade the delivered price below,
at and above 10 units, and grade the submitted tests separately. A passing
suite alone does not meet them. Skillz does not rerun the tests, so only a
live run shows how the judge scores a submission.[^checks]

## What a later vendor post adds to suggestions 1 and 2

Anthropic's [Rethinking Claude Code best practices](../sources/rethinking-claude-code-best-practices.md) (2026-12-16) asks for the same acceptance check before the code, and adds two steps that this page does not have: a person reads the tests before the work starts, and a permission rule stops the agent from editing them. Easy-cheese does neither as a control.

> ⚠️ Conflicts with [acceptance-demonstration-press-fold-001](../adr/acceptance-demonstration-press-fold-001.md): the ADR retired the RED gate, so Cook reports first coverage and nothing locks the tests. The ADR stays in force. See [the conflict list](../architecture/human-agent-control-roles.md#conflicts-with-recorded-easy-cheese-decisions).

A portable form of the lock is the digest in suggestion 5: record the digest of the acceptance check at dispatch, and reject a candidate that changes it.

## Wiki drift found during this ingest

Before adopting suggestion 2, reconcile pages that still describe `/cut` and
`GateReceipt` as live: `architecture.md:78`, `domain-model.md:175-205`,
`red-gate-environment-gotchas.md`, and the `adr/outer-tdd-gates-00*` set.
`adr/outer-tdd-gates-004.md:13` says Mold locks a Test Contract for every
criterion; `skills/mold/SKILL.md:79` says the section is optional.

## Validate before adopting

Pick one real failure where unit tests passed and live behavior failed. Run
the current pipeline and the candidate method on the same task, base, model,
and budget. Judge both with a check the implementing agent cannot edit.
Report first-attempt success, eventual success, repair time, and review
defects separately.

[^scope]: Thangarajah, Chen and Hassan, [§VII.B–C](https://arxiv.org/pdf/2612.26833#page=8).
[^cook]: `skills/cook/references/tdd-loop.md:19-31`, `skills/cook/references/package-report.md:48-56`, `skills/press/references/gap-analysis.md:13-36`.
[^replay]: Measured at `d7b0c741` with the embedded gates and recorded examples that existed then. #1027 and #1028 later removed both.
[^checks]: `skills/cook/evals/journeys.json`, criteria `bulk-discount-range`, `bulk-tests-delivered`, `a-to-d-tested`, `tested-change` and `verified-result`; `skills/cook/evals/journeys.md`, section Judge evidence. See [journey eval gates](../architecture/journey-eval-gates.md#what-a-criterion-proves).
[^skill]: Han et al., [SWE-Skills-Bench](../sources/swe-skills-bench.md), section 4.2.
[^library]: Thangarajah et al., [skill library study](../sources/when-skill-libraries-help-coding-agents.md), sections V–VII and IX.

_Source: [behavioral-acceptance-ears-loops](./behavioral-acceptance-ears-loops.md) applied to easy-cheese at `336258e0`; adoption status checked against `main` at `a2dd965d` with `git log` and `git blame` (ingest hash 6d421b1038840498); vendor post section from ingest hash fdccaebec6490340; suggestion 7 draws on Han et al. (v2) and Thangarajah et al. (v1); verification scope section from Thangarajah et al., arXiv:2612.26833; adoption status checked again against `main` at `050143da` (ingest hash df00e45b4347b642) · Updated: 2026-12-31 · Supersedes: "None of these is adopted" · 2026-12-20; the adoption status at `a2dd965d` · 2026-12-31_
