---
name: cook
description: >-
  Implement an approved spec or focused task through stale-safe source edits.
  Use this skill when the user says "implement this", "cook this spec", or "fix this bug".
  Use it for `/cook .cheese/specs/<slug>.md`.
  Also use it when the user says "go" with clear acceptance criteria.
  Run it alone for an unambiguous task.
  Use `--prototype` when the user says "prototype this", "go prototype it", or "spike this out" and wants to refine the result round by round.
  A spec helps but is not required.
  Do not use it for fuzzy planning (`/mold`).
  Do not use it for no-write discussion (`/culture`) or review-only work (`/age`).
license: MIT
metadata: {dispatches-agents: true}
---

# /cook

## Contract

`cook(spec_ref, correction = false) -> handoff(next = age | mold | done)`.

Cook returns `next: mold` for a specification failure.
A fan run also returns `next: mold` for a stalled remediation scope, a curd that does not pass, or partial coverage.

For behavior work, Cook owns first acceptance coverage before Press. This is a reported obligation, not a gate.
Test first where practical. Cook does not load a gate receipt.
Use `correction = true` only for a Press finding or `coverage_gap`.
Refuse to plan or run concurrent writers in one checkout, even on request or for disjoint files.

**Spec-hold refusal:** Check the selected spec before editing, including on follow-ups.
For `execution_holds` or a `do-not-implement`/`do-not-proceed` `request_directive`, name the hold and stay read-only.
Refuse even a stub or test. Resume only after a fresh user decision and a reread of the updated spec confirming removal of the hold.

## Phase entry

Run `python3 skills/cook/scripts/cook.pyz wheypoint-resolve --ref <slug>`.
`authoritative` uses the record; its `working_context` is the first batched `tilth_read`.
`not-found` proceeds cold; `legacy` shows its source and slug, then proceeds.
`gated`, `ambiguous`, and `error` stop and show the payload.
Show advisory `stale-commit` and `grounded-path-missing` findings.
Keep its `record.revision_id` as `<base>` ([§ Base revision](../cheese/references/handback-contract.md#base-revision)).

## Inputs

Read explicit spec paths verbatim.
Resolve a bare slug to `path` from `python3 skills/cook/scripts/cook.pyz artifact-path specs <slug>`.
A Mold spec path or finalized direct inputs enter through § Mold-to-Cook ingress.
Flags:

- `--auto` names the default: after the in-Cook Press loop, Cook chains `/age → /cure → /plate` without a question.
- `--safe` pauses for the `## Handoff` menu, not before Press.
- `--prototype` follows [prototype mode](references/prototype-mode.md). **Discard** means preview only.
  List the files and branch, ask for a separate yes and stop.
- `--hard` propagates through `/plate`.
- `--open-pr` is accepted and the default.
- `--resume <slug>` resumes a typed fan handoff and its referenced artifacts.
- `--result <path>` runs a ready Mold result.
- `--spec <spec-path>` names the selected Mold spec. A plan whose `dependencies` cross `landing.layers` is refused before coder dispatch.

Optional context payload:

- `handoff_context.wiki_hits` carries `{page, line, why}` entries from the repository wiki corpus.
  The key is optional, and its default is absent.
  Reject an entry that omits `page`, `line`, or `why`.
  Show every accepted hit in the **Contract** step and prefer it over an invented approach. See [the payload](../cheese/references/handoff-gate.md).

### Standalone fast-path

`/cook` bypasses `/mold` only when the inputs, outputs, scope, and verification are clear.
The task must name a bug or call site in one or two files and have a failing test or an expected-output check.
No leverage trigger may fire; see `../cheese/references/routing-policy.md` § Leverage triggers.
When a trigger fires or an ambiguity check fails, change no file: name the trigger or gap, hand the task to `/mold`, and offer no way around it.

## Flow

1. **Contract** — Before editing, tell the user the behavior, non-goals, scope and gate command.
   With it, print an input block, or `input block skipped: no new parameter`. No block, no code.
   Give each new parameter separate `negative`, `too large` and `empty` lines, if its type allows them, plus any other kind that no criterion names.
   Never merge kinds, such as `any number`:
   `<parameter> <kind>: <result>, from "<quote>"`. Quote the spec, the user or code that decides that result, such as "at most" for a range.
   A formula or missing validation names no value. Values passed to existing code keep its behavior.
   A missing maximum alone is no question: if a rule still gives a sensible `too large` result, quote it.
   If a line has no quote, ask and end the turn without editing, even mid-build. Otherwise, do not ask.
   Reporting an assumption does not settle it. In prototype mode, ask after the spike.
   Then, before your first edit, create `.cheese/proof/<slug>.md` with this block. List each thing that must be true for you to verify the claim and the behavior 100% ([rules](../cheese/references/verification-conditions.md)):

   ```text
   Proof: <the claim, as a person observes it>
   - check: <the command that shows it>
   - holds: <condition> (<evidence>)
   - make true: <condition> (<work to do first>)
   - cannot: <condition> (unproven: <gap>; reduced claim: <what holds>)
   ```

   Print the shape-check block from `../mold/references/shape-check.md`, or the line `shape check skipped: single-module change` per `shape-check.md` § When to skip. No block, no code.
   If `.cheese/glossary/<slug>.md` exists, use its canonical terms.
2. **Implement** — Save behavior tests in the project suite, not just one-off checks. For a threshold, test below, at and above it.
   Reproduce Press findings without changing the existing test.
3. **Validate** — Run relevant gates. Read all output. Verify each claim against the change.
   Check that the saved test rejects a wrong result. For non-behavior work, check the changed surface directly.
4. **Taste-test** — Inline only for one file, no new public surface, <~40 changed lines and no risk flag.
   Otherwise use fresh-context review. Two rounds max. See `references/tdd-loop.md`.
5. **Press loop** — For behavior work, a passing suite starts Press, not handoff.
   Dispatch a fresh-context Press agent. If unavailable, draft the report and run Press inline now.
   Run an adversarial test: can the original problem still occur with the suite green?
   Follow [the loop](references/press-loop.md) until green or halted. Skip only for non-behavior work or `next: mold`.
6. **Hand off** — Run the named gate this turn and read all output. Only then write `status: ok`, including in the report file.
   For behavior work, run project tests after Press and cleanup. Rerun after any edit to code, tests or temporary helpers.
   Finalize the report (bug fix: find same cause elsewhere) and slug. In the reply, name the report path and `next:`. Give the command, result and counts without hedging.
   For behavior work, name the saved test, what it caught, the Press attack and its observed result.
   Disclose inline Press: same context, no fresh worker or independent review.

## Fan pathway

Plan for the stated host. Start all ready curds in one message, at most four at a time, one worktree each.
When one ends, merge it alone (compare, combine, check, merge), then at once start what became ready.
Send a refused curd back at most twice; ask the user on the third refusal.
If the host cannot learn that one sub-agent ended, run waves. Without parallel agents or separate worktrees, run sequentially in plan order. Say why once.
Read [the pathway](references/fan-pathway.md).

**Fast path.** Use the single-coder path for one low- or medium-blast-radius curd.

**Curded.** Require a bound `spec_ref`, `planner_result_ref`, `plan_ref`, and exact `MoldCookCoverage` from a ready Mold finalization. The host validates them before `execute_bound_plan` dispatches any writer.
Run `cook(CurdPlan) → reviewer(age)` with confirmed diagnosis and `CureDiagnosisBinding` through the fan state machine until clean, stalled, or blocked.
Each curd's Cook loop runs its own Press loop.
After the last merge, run Cook's integrated acceptance check on the merged tip.
No global post-merge Press runs.
Incomplete fan work never emits `next: press`; stalls route to Mold remediation planning.

**Un-curded.** Use one coder. For big work, announce "12 ACs -> 5 curds, 4 at a time, up to 25 agent dispatches." and start. Ask only with `--safe`.

Clean up with `python3 skills/cook/scripts/cook.pyz worktree teardown`.

## Baseline capture

Fan mode records its quality-debt comparison before any curd cooks; bare mode records it on the pre-change tree.
Follow [quality gates](references/quality-gates.md).

For source changes, follow [source routing](../cheese/references/code-intelligence-routing.md) and [portability](../cheese/references/harness-portability.md).
`slash commands are host renderings, not the control model`; invoke the equivalent installed capability.

## Quality gates

Run only existing project commands: the most relevant tests, then lint, type, and build commands.
Do not remove, skip, or weaken a test to make the change pass.
Judge gate failures against the baseline per [quality gates](references/quality-gates.md).

[Writer views](references/writer-views.md) generates the schemas inline.

## Output

Use [the house style](../cheese/references/formatting.md) and [package report](references/package-report.md).

## Handoff slug

Write a minimum-shape handoff slug at the top of `.cheese/cook/<slug>.md`, above the report. Schema:

```markdown
status: <canonical status field>
next: mold | age | done
artifact: <path to the upstream artifact this run consumed, or empty>
taste_test: inline-pass | dispatched-pass | revised | deferred-to-orchestrator
durable_flags: none | <one line per flag: what durable knowledge changed -> target wiki page>
baseline: none | <path to the baseline artifact — shape in references/quality-gates.md § Baseline block shape>
<one-line orientation: what cook changed>
```

Use the handback contract's `status:` grammar.
`artifact:` names the upstream artifact that this run consumed. For a Mold route, use the approved spec path.
Do not point `artifact:` at this Cook report.

Write a typed fan result with:

```text
python3 skills/cook/scripts/cook.pyz write-handoff-artifact \
  --slug <slug> --status <status> --phase cook --next age [--base <base>] \
  --artifact <artifact-path> --orientation "<one-line orientation>" \
  --payload-schema https://schemas.easy-cheese.dev/curd-result \
  --grounded <path[#start-end]> \
  --body-file <path to the package report body>
```

Pass `--body-file` to keep the package report in the same file.

For a replan or a specification failure, use `--next mold` with the `https://schemas.easy-cheese.dev/planner-request` payload.
[The pathway](references/fan-pathway.md) defines each request kind.
These `phase` and `next` values route only the legacy handoff file; the validated `CurdPlan` and normalized `CurdResult` remain the live fan state.
In a fan run, read each phase's handoff slug file from disk, not from stdout.

For `next:`, use `age` after the Press loop returns `green` and after non-behavior work, `mold` after a spec failure, and `done` only at true completion.
Never publish `next: press` or `next: cook`; `needs-context` is a parent-owned same-phase retry.
Omit `taste_test:` when its cost gate does not apply.

Use `durable_flags: none` unless architecture, protocols, conventions or rationale changed. Name each target wiki page.
For `baseline:`, link the optional [comparison artifact](references/quality-gates.md).
Each key takes one line, so never inline the mapping.

## Handoff

**Pipeline:** culture → mold → cook (⇄ press) → age → cure → plate

`next: mold` skips Press, Age and the menu: return to Mold.
Other behavior work needs green Press before `status: ok`, a review offer or a menu.
If it has not run, run it now. On halt, report why and stop.
Ask for no other approval between phases; see [the handoff gate](../cheese/references/handoff-gate.md).
Follow `## Auto mode` this turn unless the user limits the chain.

With `--safe`, show the **Standard forward-step menu** from the handoff gate instead:

- **Review the change** *(recommended)* — `/age <slug> --safe --open-pr`.
- **Plate it** — `/age <slug> --auto --open-pr`: run the remaining review chain, then `/plate` resolves topology and publishes.
- **Checkpoint & stop** — `/wheypoint`.
- **Stop** — dispatch none.

After either review choice, Age owns the loop and its publication.
The menu never offers Press.
Do not dispatch before selection.
Run the selected command immediately.

## Auto mode

Read [auto mode](references/auto-mode.md), then start `/age <slug> --auto`.
Cook owns the one terminal `/plate` dispatch, in the linear chain and in the fan pathway.
A terminal Age is publishable only with `next: done`.
`next: cure` or a missing `next` halts the chain, unless the user deferred every remaining finding.
Show each stopping report and reason; never downgrade the result.

## No-chain isolation directive

A spawned phase agent does not chain forward by itself; the orchestrator controls the chain.

## Rules

- Keep changes scoped to the accepted contract.
- Build for the reviewer on the first pass: `references/tdd-loop.md` § Reviewable by construction.
- Keep import direction and crust integrity per [sliced bread](../cheese/references/sliced-bread.md).
- Stop before a new crust export, a cross-slice import of an internal, or a schema or contract change the spec does not name. Ask the user.
- Do not invent architecture that the spec already rejected.
- If the request or spec rests on a false premise, stop and show it before coding. Never satisfy it literally.
- Apply the shared voice kernel in `../age/references/voice.md`; start the report with the answer and name loaded assumptions in the contract.
- Mark residual risk as `certain | speculating | don't know`.

## Agent resolution

Resolve through [agent resolution](../cheese/references/agent-resolution.md).
A coder implements. A reviewer taste-tests.
Harvest and plate stay parent-owned.

| Work | Preferred types | Permissions/isolation | Minimum power | Effort | Fallback |
| --- | --- | --- | --- | --- | --- |
| Decompose the spec | planner, general | write (manifest only), fresh-context | powerful | high | compatible planner, then general |
| Press loop | coder | write (tests only), fresh-context preferred | default | medium | general, then inline in the Cook session (`degraded: true`) |

The handoff carries the `agent_resolution` block.

See [commands](references/commands.md).

## Mold-to-Cook ingress

A saved Mold spec is not execution authority. Start Cook only when the user requests the selected scope and route.
A standalone task, including `--spec` alone, may skip finalization.
Refuse a non-`ready` `--result` file; a ready one passes `cook.pyz validate-result` before `execute_bound_plan`.
Follow [the pathway](references/fan-pathway.md) § Direct Mold-to-Cook ingress.
On a change here, run [the scenarios](references/evals.md).
