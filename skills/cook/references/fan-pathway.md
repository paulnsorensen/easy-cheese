# /cook — Fan pathway mechanics

This file defines the full mechanics for `/cook`'s fan pathway.

It covers the existing-handoffs guard, typed Planner-to-Cook-to-Cure execution, mode selection, publication topology, and the optional milknado seam.

It also covers ready dispatch, the merge turn, worktree harvest, recovery, and resolution provenance.

`SKILL.md` defines the three-shape gate and the limit of four curds.

This file defines the executable pathway after that gate.

The canonical `PlannerResult` and its validated `CurdPlan` always provide semantic authority.

A handoff file records resumable evidence.

Legacy manifest state is not live workflow state.

Never read legacy manifest state to select the phase to execute.

## Existing handoffs guard

Before planner dispatch for an un-curded big spec, check these files:

- `.cheese/cook/<slug>.md`
- `.cheese/press/<slug>.md`
- `.cheese/age/<slug>.md`
- `.cheese/cure/<slug>.md`

If any file exists, stop and print only the files that exist.

Tell the user to run `/cheese --continue <slug>` to resume from the latest typed handoff.

Alternatively, tell the user to remove the listed files to start fresh.

Never silently remove an existing handoff:

```
Slug `<slug>` has existing handoffs:
  .cheese/cook/<slug>.md     (when present)
  .cheese/press/<slug>.md    (when present)
  .cheese/age/<slug>.md      (when present)
  .cheese/cure/<slug>.md     (when present)
Use `/cheese --continue <slug>` to resume from the latest typed handoff, or
remove the listed files to start fresh.
```

Read a handoff with the phase and the slug, not with a path:

```text
python3 skills/cook/scripts/cook.pyz read-handoff-slug --phase <phase> --slug <slug>
```

The command exits with status 2 when either flag is absent.

## Canonical planner → Cook → Cure steel thread

The live fan route has one typed path.

Do not use the legacy curd-block decomposer as the semantic planner.

Do not pass raw mappings between phases.

Do not create a preflight helper.

1. Build a `PlannerRequest` from the authored spec.
   Select the request kind from the failure class, as `## Planner request kinds` defines.
   Dispatch the planner with
   `easy_cheese.shared.workflow.plan(request, dispatch, repository_root=base_checkout)`.
   Use the checkout that holds the base code as `base_checkout`.
   The planner returns a `PlannerResultWriterView`.
   `plan` materializes this view into one `PlannerResult`.
   If `PlannerResult.plan` is absent, stop before any worker dispatch.
   Preserve the failure in the handoff.

2. Take `planner_result.plan`.
   Call `easy_cheese_schemas.validate_curd_plan`.
   Use the returned `CurdPlan` for every subsequent operation.
   Validation is the preflight.
   Complete validation before the first Cook writer, reviewer, or diagnosis dispatch.

   Read a `.curd-plan.json` artifact through `easy_cheese_schemas.schema_runtime.load_curd_plan`.
   `load_curd_plan` accepts a decoded JSON mapping or raw JSON, structures it into a typed `CurdPlan`, and runs `validate_curd_plan` on that value.
   `load_curd_plan` rejects YAML or Markdown frontmatter as the wrong artifact format.
   Never pass a decoded JSON mapping straight to `validate_curd_plan`.

3. Start each curd of `CurdPlan.curds` when its dependencies are merged and no excluded curd is active.
   A blocked prerequisite produces a deterministic blocked `CurdResult` for its dependents.
   Never use declaration order instead of the plan's dependency graph.

4. Keep the linear path on `easy_cheese.shared.workflow.cook` with the validated plan.
   The host resolves every `ArtifactRef` with `resolve_artifact`.
   The host finalizes exactly one `CurdResult` for each selected curd through `normalize_agent_output`.
   Treat writer output only as an observation.
   The host owns identity, digests, provenance, dispositions, and coverage.
   Executor or normalization failure still produces a host-finalized blocked result.
   Never produce zero results for this failure.

   For fan topology, route the validated plan and selected curd IDs through
   `easy_cheese.skills.cook.preparation.fan_execute.execute_fan`.
   `execute_fan` adapts the existing writer, review, diagnosis, and acceptance-check dispatches
   into `run_fan`, which owns the progress-aware state machine.

   The host passes three Press-related inputs to `execute_fan` and `execute_bound_plan`.
   `dispatch_press` runs one Press round; a host without sub-agents runs that round inline, per [`press-loop.md`](press-loop.md) § Dispatch.
   A behavior curd with no `dispatch_press` fails fast at start, before any Cook dispatch.
   `dispatch_acceptance` runs the integrated acceptance check.
   `non_behavior_curds` names the curd ids exempt from Press.

   `curd_checkouts` gives each curd its own Git worktree, and it turns on parallel curds.
   It selects the fan path even for a plan with one curd.
   It needs `dispatch_acceptance`, which checks a curd before its merge; without it, the run fails before any dispatch.
   `open(curd)` returns the worktree of the curd, and returns the same worktree after a resume.
   The engine opens one worktree at a time, so do slow setup in the writer, not in `open`.
   The writer context names the worktree in `repository_root`, and the writer must commit its work there.
   It also holds the `writes`, `provides`, and `needs` of the curd; put them in the brief of the writer with the name rules of `curd-prompt.md`.
   Until `integrate` runs, the code of the curd exists only in its worktree.
   Press, the Age of the curd, and its diagnosis must therefore work in that worktree, not in the shared checkout.
   Press receives the curd; the `result/<n>/` part of a review or diagnosis ID gives the position of the curd in the plan, from 1.
   `combine(curd, checkout)` brings the merged code of the shared checkout into the worktree, as `git rebase` or `git merge` does.
   Resolve a text conflict there, with `/melt`, or regenerate a generated file, and return only when the result is committed.
   The engine then checks the curd through `dispatch_acceptance` with the scope of that curd, so run that check in the worktree.
   `integrate(curd, checkout)` brings the commits of the curd into the shared checkout, and does no other work.
   `restart(curd)` drops the refused work and returns a fresh worktree of the merged code; a repeated call must be safe.
   After a refusal, the writer context holds the reasons in `rework`; put them in the brief of the writer.
   The engine stops the run when a worktree has uncommitted work; commit that work, then resume.
   A commit that you add to the shared checkout outside `integrate` makes the engine refuse the resume.
   The dispatch callbacks can run on several threads at once, so they must be thread-safe.
   Without `curd_checkouts`, all writers share one checkout and `execute_fan` runs one curd at a time.
   A resume must keep the choice of its first run; the engine refuses a resume that adds or drops `curd_checkouts`.

5. `run_fan` starts every curd that can run, and it does not wait for the others.
   With `curd_checkouts`, at most four curds run at a time, and one merge turn at a time merges the finished curds.
   When a curd ends, the engine merges it and at once starts each curd that is now ready.
   A resume never repeats a merged curd.
   When one curd raises a host error, the engine starts no more curds; its running siblings finish and keep their results, and then the error propagates.
   The outcome lists each rework in `reworks` and each open decision in `user_questions`; report both to the user.
   A blocked prerequisite produces a deterministic blocked `CurdResult` for its dependents.
   Never use declaration order instead of the plan's dependency graph.
   A failed review starts a host-controlled Review → Diagnosis transition.
   The diagnosis callback returns a `DiagnosisResultWriterView`.
   The canonical normalizer produces a `DiagnosisResult`.
   Only a confirmed result can continue to Cure.
   Bind the result to the exact source plan and curd.
   Use `easy_cheese.shared.workflow.bind_diagnosis(plan, curd, diagnosis_result)`.

6. The linear path calls `easy_cheese.shared.workflow.cure` with the same validated `CurdPlan`.
   The fan path calls its adapted Cure callback through `run_fan`.
   Supply the complete tuple or mapping of `CureDiagnosisBinding` values.
   Before dispatch, Cure validates each binding's plan reference, curd reference, digest, and confirmed disposition.
   Cure then repeats artifact resolution and host-owned `CurdResult` normalization.
   Never accept a diagnosis from another plan or curd.

The direct `plan` → `workflow.cook` → `bind_diagnosis` → `workflow.cure` calls define the linear steel thread.
The accepted fan handoff uses `execute_fan` → `run_fan` without a second workflow state machine.

`run_workflow` is the typed convenience entrypoint when a host requires one call.

Use `phase="cook"` or `phase="cure"` with the same binding requirements.

`run_workflow` does not define a separate semantic path.

## Planner request kinds

Cook emits the validated request. Mold owns planning after a Cook failure.
Cook never plans on its own after a specification failure.

Select one `PlannerRequestKind` for each failure class:

| Failure class | `kind` | Required fields | Rejected when |
| --- | --- | --- | --- |
| The spec has no plan yet | `decompose` | `objective` | `source_plan_ref` is present |
| A deliberate replan of an approved plan | `replan` | `objective`, `source_plan_ref` | `source_plan_ref` is absent |
| A specification failure during execution | `remediate` | `objective`, `source_plan_ref`, at least one `evidence` entry | `source_plan_ref` or `evidence` is absent |

Every request also requires `contract_version` and `request_id`.
Publish the validated request, then name its typed pointer in `artifact:`.
Write `next: mold` with the `https://schemas.easy-cheese.dev/planner-request` payload schema.
Use `status: ok`, because `gated` and `halt` stop the chain.

## Mode selection

Select linear or fan mode deterministically.

Do not use deliberation to select the mode.

`src/easy_cheese/shared/fanout/mode.py` is the single source of truth.

`PARALLEL_THRESHOLD = 2`.

`select_mode(curds)` returns `"parallel"` when `len(curds) >= PARALLEL_THRESHOLD`.

This condition means 2 or more curds.

Otherwise, `select_mode(curds)` returns `"linear"`.

The installed route exposes the same selector as `python3 skills/cook/scripts/cook.pyz mode --count <curd-count>`.

Get the count from the validated `CurdPlan`.

Never get the count from a legacy phase file.

**No-plan fallback.**

Use `select_mode_from_score(score)` only for a PR or fresh branch without a planner handoff.

It returns `"linear"` when `score <= DECOMPOSE_FIRST_THRESHOLD` (250).

It returns `"decompose-first"` above this threshold.

It never returns `"parallel"`, because no validated plan says what each curd writes.

**Fast path.**

Use the fast path when `/mold`'s curd-count hint = 1 and the blast radius is low or medium.

Skip the decomposer spawn.

Use the single-coder path.

The 1-curd spec runs in linear mode.

Trust the hint only to skip work, never to pick parallel or bypass `validate_curd_plan`.

## Publication topology preflight

Run `/plate` in topology-preflight mode when the selected mode is `parallel`, no pull request exists, and the user did not exclude publication.

Complete this decision before Phase 1 seed or any worker commit.

Derive `plate_layout` from the spec's `landing.shape` first, via `easy_cheese_schemas.manifest.plate_layout_for`.

Record that derivation. When the spec has no `landing` block, `/plate` decides the shape from the curd plan.

The decision rules live in [`../../plate/references/topology.md`](../../plate/references/topology.md). Follow them. Do not restate them here.

Record `plate_layout` and the chosen `shape` in the typed handoff evidence.

Read `plate_layout` and `shape` from that evidence.

Pass both values to the PR planner as `{plate_layout}` and `{shape}`.

Apply the policy `do not decide twice`.

Do not use a legacy manifest to make this decision.

Preserve the detected topology for existing PRs.

Keep a run commit-only when the user excluded publication.

Complete this decision before the Phase 1 seed or any worker commit.

**Seed (coder).**

After you fix the topology, prepare only files that two or more curds share.

Do not hide curd-owned behavior in the seed.

## Milknado seam

Before any curd runs, probe which role the available toolset supports.

Use `src/easy_cheese/shared/fanout/milknado.py::probe`.

The installed route exposes the probe as `python3 skills/cook/scripts/cook.pyz milknado --tools "<available tool names>"`.

The probe returns one of three roles:

- **`engine`** — Both `milknado_todo_claim` and `milknado_node_verify` are present.
  Milknado owns the DAG, per-node worktrees, and verify-until-green process.
  A Milknado task carries prerequisites only, not the `exclusions` of the plan.
  `/cook` therefore claims a node only when [ready dispatch](#ready-dispatch) calls its curd ready.
  `/cook` dispatches the typed curd operation for each claimed node.
  The [merge turn](#merge-turn) applies in engine mode too.
- **`tracker`** — Only `milknado_todo_add` is present.
  Milknado records typed curd status but does not run curds.
  `/cook` still owns native fan-out.
- **`none`** — No milknado tools are present.
  Native fan-out owns worktrees from start to finish.
  Native curds self-verify once in-worker.

This parity difference is deliberate.

Native curds self-verify once.

Milknado verifies until green when it is present.

Announce milknado's absence once.

Then proceed.

`none` never blocks the workflow.

`none` never changes the typed contract.

## Phase-chain topology

| Stage | Chain | Canonical handoff |
| --- | --- | --- |
| Planner | `planner-request → PlannerResult → validated CurdPlan` | `PlannerResult` |
| Per curd | `cook (with its Press loop) → age ↔ cure` until clean, stalled, or blocked | `CurdResult` + remediation state |
| Post-merge | `integrated acceptance check → age ↔ cure → age` over the merged typed results | final `CurdResult` |
| Per curd, non-behavior work | `coder(cook) → age ↔ coder(cure)` until terminal | `not-applicable-curd` |
| Post-merge, non-behavior work | `age ↔ cure → age` | `not-applicable-postmerge` |

Per-curd workers own incomplete implementation slices.

Each behavior curd runs its Press loop inside its own Cook phase.
The orchestrator dispatches Press after each behavior Cook and owns the round count; non-behavior curds skip it.
Per-curd workers never run a global Press.
The orchestrator also bounds each Press loop at six rounds in total. A seventh round never starts. The run halts with `halt: press-round-limit` and routes to Mold.

The progress-aware state machine records each review, Cure receipt, debt score, and stop reason.
A clean review completes the scope. Two non-improving reviews stall the scope and route to Mold remediation planning.
A blocked scope blocks every dependent curd without worker dispatch.

After wiring and merge, the orchestrator runs one integrated acceptance check, then the Age/Cure chain, only after every curd passes.
The integrated acceptance check is not a Press run.
Incomplete fan work never emits `next: press`.

The host still records one normalized result.

The host also keeps the plan's dependency closure consistent.

A failed review never continues directly to Cure.

The host must materialize and confirm a diagnosis.

Then the host must bind the diagnosis to the exact curd.

Publish a terminal age only when it writes `next: done`, or when the user deferred every remaining finding.

**Projected dispatch count.**

The progress-aware loop has no fixed per-curd phase table.

Count one Cook, one Age per review, and one Cure per selected finding round.

A clean first Age skips Cure.

A stalled or blocked scope stops its loop and routes to Mold.

Count one Press dispatch per behavior curd for each Press round.
There is no global Press dispatch.
A rework repeats the full chain of its curd, at most twice.
Non-behavior curds add no Press dispatch.
Count the integrated acceptance check once per post-merge round.

Exclude wiring dispatches.

Wiring rows exist in the manifest, not the curd block.

## Ready dispatch

A curd is ready when every curd it depends on is merged and no active curd excludes it.
A curd is active from its start until its merge or its end.
Two curds exclude each other when both write the same name; the `exclusions` of the plan list these pairs.
In a stack, the curd of the lower layer goes first: the curd of the upper layer waits until that merge, or until the lower curd ends.

- **Start all ready curds together.**
  When the host dispatches the sub-agents itself, put one spawn call for each ready curd in one message.
  One blocking spawn call per message makes the run serial.
  Give each sub-agent the absolute path of its own worktree.

- **Run at most four curds at a time.**
  When more than four curds are ready, start first the curd with the longest chain of dependents, then the curd with the most exclusions, then follow plan order.
  Start the next one as soon as a place is free.

- **Do not wait for the other curds.**
  When one curd ends, merge it in the merge turn, then at once start each curd that is now ready.
  A slow or failed curd does not cancel its siblings.

- **Advance curds independently.**
  When several curds wait for the same kind of phase, put their Press, Age, or Cure calls in one message too.

- **Record in plan order.**
  Report results in plan order, not in the order in which the curds finish.

- **Wave fallback.**
  Some hosts cannot learn that one sub-agent ended while others still run.
  On such a host, start up to four ready curds together, wait for all of them, merge each one, then start the next group.
  Say once that the run uses waves, and give the reason.

- **Sequential fallback.**
  Run the same curds one at a time, in the same start order, when the host cannot run sub-agents in parallel or cannot give each curd its own worktree.
  Say once that the run is sequential, and give the reason.
  Never let two writers use one checkout at the same time.
  Record `topology: sequential` in the `agent_resolution` block and state the reason.

## Merge turn

Merge one curd at a time, on every host.
When several curds wait, take them in plan order.
`execute_fan` runs these steps itself; a host that dispatches the sub-agents runs them by hand.

1. **Compare.** List what the curd changed, from the point where its worktree started: each function, method, class or constant of a Python file, and each other source file as a whole.
   Tests, prose, lockfiles, generated files, and code outside a symbol give no name.
   For each name that its `writes` in the approved plan do not declare, look at the other curds that are active or that merged after this worktree opened.
   When one of them declared or changed the same name, send the curd back.
2. **Combine.** When another curd merged after this worktree opened, bring the merged code into the worktree with `git rebase <orchestrator-branch>`.
   Resolve a text conflict here, before the checks: use `/melt`, or regenerate the file when a tool generates it.
   Never resolve it in the shared checkout.
3. **Check.** Run the checks of the curd in its worktree, on the combined code.
   When a check fails, send the curd back.
   When a check cannot run, do not count it as a failed check; report the fault.
4. **Merge.** Another curd can start or change code during the checks, so compare the names again as in step 1, and send the curd back when a name is shared.
   Harvest the commits into the orchestrator branch, then start what became ready.

**Rework.** A curd that you send back starts again from the merged code, after every other curd that it met is merged or has ended.
Tear down its old worktree and create a new one.
Make one refusal of all shared names: name every other curd and every shared name in it.
Put the cause in the new brief: the curds and the shared names, or the failed check.
For a shared name, also record in the run state that both curds write it.
For the rest of the run, count it as part of the `writes` of both, for exclusions and for the compare step.
In the compare step, it counts only for the other curds, never as declared by the curd that you merge.
Cook, Press and Age then run again for that curd.
The limit is two reworks for each curd, for either cause.
On the third refusal, stop the curd and the curds that depend on it, let the others finish, and ask the user what to do.
Ask as [`ask-user-question.md`](../../cheese/references/ask-user-question.md) defines.
Report every rework, because a rework can hide a fault in the curd that merged first.
In a stack, a rework can put code of an upper layer under a lower one. The layers then no longer split; publish by the conflict rule of [`topology.md`](../../plate/references/topology.md).

## Recovery and aggregate gates

- **Worker exhaustion.**
  Runtime context pressure reaches the host as `WriterBudgetExceeded`, not a raw worker handback.
  When the host handles that exception, manual orchestration does not persist a duplicate checkpoint.
  A direct worker returns `status: needs-context: <one-line gap>` with compact observations, about 2,000 tokens maximum.
  Observations list completed work, remaining work, up to 16 targeted `path#start-end` entries, gates, worktree and base, and locked decisions.
  The worker does not guess an artifact or next phase, and it does not run checkpoint at the hard limit.
  The parent delegates checkpoint persistence to the Wheypoint capability as one structured checkpoint task.
  The task follows Wheypoint's `validate` then `checkpoint` commands; only that skill documents their executable form.
  Each command over an existing record passes `--base` with the `revision_id` the parent read; after a compaction, the parent reads again first.
  Use Cook's `wheypoint-resolve` command for retry resolution.
  Require resolver outcome `authoritative` with a non-empty, validated `working_context`.
  The first source read contains only the resolved ranges.
  Start one fresh writer in the same Cook phase and worktree.
  Set `--retry-count 1`.
  Missing, invalid, or empty observations; failed save or resolve; or a second `needs-context` halts.
  The parent never implements the unfinished slice.
  This is same-phase orchestration, not a Cook→Cook transition.
  Known-false lead: the compiled registry has no `cook -> cook` route; do not re-investigate or publish `--next cook`.
  The published `write-handoff-artifact` remains `--phase cook --next age`; the checkpoint is not that terminal phase artifact.
  Pass that command `--base` with the `revision_id` from Cook's `wheypoint-resolve` when a record exists.
  The host finalizes the blocked `CurdResult` and continues to harvest the other results.

- **Aggregate-gate conflict.**
  After you harvest every passed curd, run the project gates over the merged tree.
  When the gate output exceeds one screen, dispatch a `gate-runner` (`cheap` / `low`, no-write) and read its failures-plus-counts digest instead of the log.
  Distinguish a real cross-curd conflict from harmless generated drift.
  A real cross-curd conflict occurs when curds pass individually but collide in aggregate.
  The post-merge Cure can absorb harmless generated drift.
  Never automatically resolve a real conflict.

- **Compute the verdict** —
  Normalize each typed `CurdResult`.
  A halted result stops the workflow.
  A clean review finalizes that curd without another Cure.
  A stalled or blocked scope routes to Mold remediation planning.
  After wiring and merge, the project gates must pass before the global post-merge chain.

- **Stall report.**
  A stalled, capped, or blocked scope stops silently unless the orchestrator reports it.
  Write the stall report as visible prose before the Mold route and before any question.
  Name the curd, each Age and Cure pass with its findings, and why the fixes did not converge.
  Name the worktree branch that holds its commits.
  When the stall needs a design decision, weigh each option and its trade-off in that prose.
  A question can confirm only an option that the report weighed.
  Follow the freshness rule in [`ask-user-question.md`](../../cheese/references/ask-user-question.md).
  After the answer, state the selected option and the next dispatch in prose before the dispatch.

## Worktree harvest and teardown

- Give each curd its own worktree.
  First create the worktree when the host has no native worktree-isolated sub-agent primitive.
  Use `python3 skills/cook/scripts/cook.pyz worktree create --slug <id> --base <orchestrator-branch>`.
  The command returns `{path, branch}`.

- Create the worktree of a curd just before you start its sub-agent, so that it holds all the merged code.
  Then start the curds as `## Ready dispatch` defines.

- Run the disposition-specific chain for each curd.
  The phases of one curd stay sequential; the curds overlap.
  Persist one normalized `CurdResult` for each curd.
  Each behavior curd runs its own Press loop inside Cook.
  Non-behavior curds skip Press.

- When a curd passes, run its merge turn as `## Merge turn` defines.
  Then tear down the harvested curd worktree.
  Keep the worktree and branch of a blocked curd until a remediation plan replaces the curd or the user abandons the run.
  They hold the only copy of its commits.

- Harvest with `python3 skills/cook/scripts/cook.pyz worktree harvest --branch <curd-branch> --onto <orchestrator-branch>`.
  Harvest copies single commits, so the curd branch must hold no merge commit; combine with `git rebase` for this reason.
  After a correct combine step, harvest finds no conflict.
  If `/melt` cannot resolve a conflict in the combine step, use per-curd PRs.
  The worktrees share one object store.
  Therefore, this operation does not require `git fetch`.

- Tear down with `python3 skills/cook/scripts/cook.pyz worktree teardown --path <worktree-path> --branch <curd-branch>`.
  A completed run with no blocked curd leaves no `worktree-agent-*` branch.
  It also leaves no stray worker directory.

- Run wiring in dependency order.
  Then run the one integrated `acceptance check → age ↔ cure → age` pass.

- `/cook` alone performs harvest.
  Cook owns the terminal `/plate` dispatch in every route.
  Never dispatch `/plate` during the run.

After each merge, persist the typed `PlannerResult`, `CurdResult` values, diagnosis bindings, reworks, and gate evidence in the handoff artifact.

These records support recovery and publication provenance.

They do not create a second workflow state machine.

## --resume <slug>

`--resume <slug>` re-enters a crashed fan run.

It loads the latest typed handoff from `.cheese/cook/<slug>.md` and its referenced artifacts.

Fail fast if the handoff is missing, malformed, stale, or unresolved.

Also fail fast if its referenced `PlannerResult` or `CurdPlan` is missing, malformed, stale, or unresolved.

Use `resolve_artifact` to resolve the references.

Run `validate_curd_plan` again before you start more curds.

Verify that every retained commit or artifact reference still exists.

Resume only curds whose typed result is incomplete or not merged.

Keep the count of reworks. A curd that its third refusal stopped stays stopped until the user decides.

Never infer progress from an old phase name.

A bare re-run has no `--resume`.

If a bare re-run finds an existing handoff, stop.

Tell the user to resume or remove the handoff.

Never silently remove typed evidence.

## Resolution provenance and the output contract

Resolve every planner, curd, review, diagnosis, and Cure dispatch against the typed-role table in `SKILL.md`'s `## Agent resolution` section.

Also use the shared protocol in [`../../cheese/references/agent-resolution.md`](../../cheese/references/agent-resolution.md):

| Work | Preferred types |
| --- | --- |
| Plan the spec | planner, general |
| Cook, press, cure, seed, or wiring | coder |
| Every age pass | reviewer |
| Taste-test per curd | reviewer (taste-test) — `default` power, `medium` effort |
| Gate digest for a curd worktree | gate-runner, general — `cheap` power, `low` effort, no-write |
| Harvest and plate | parent |

The resolver first filters required capabilities, tools, permissions, and isolation.

Then the resolver selects minimum power and maximum specificity.

A prompt-only, read-only general fallback can continue with `degraded: true`.

A missing required tool or write permission halts the workflow.

Every handoff and final summary includes the resulting `agent_resolution` block.

This block keeps the role, fallback, and degradation visible.

The fan pathway and single-coder path use the same final-summary shape.

`SKILL.md` defines this shape in `## Handoff slug` and `## Output`.

Publish a terminal age only when it writes `next: done`, or when the user deferred every remaining finding.

Otherwise, do not publish a terminal age that writes `next: cure`.

Do not publish a terminal age that omits `next`.

## Direct Mold-to-Cook ingress

A saved parent spec or early curd mini-spec is not execution authority. Start Cook only after the user selects the scope and route. A clear standalone task can use Cook's fast path without Mold finalization.

For bound curd work, Mold finalization returns `ready` only with a validated `request_id`, `spec_ref`, `planner_result_ref`, `plan_ref`, and `coverage`. It stores a durable result path, not a handoff pointer. `saved-not-ready` records unmet requirements and holds; do not dispatch a writer from that result. An explicit whole-request stop or unresolved spec hold blocks direct execution.

A plan that names files goes through Mold's `normalize-planner --base <checkout>` step. That step reads the checkout to derive dependencies and exclusions. Cook's `normalize` reads no checkout, so it cannot build such a plan.

Before any writer starts, run `cook.pyz validate-result --result <path> --artifact-root <root>`, where `<root>` is the parent of the `results/` directory that holds the `--result` file; a non-zero exit refuses execution. The host then calls `easy_cheese.skills.cook.execute_bound_plan` with the exact finalized values and the same artifact root. The shared validator resolves the spec and contracts, checks digests, matches the planner to the plan, and checks exact coverage. Complete planning selects every curd. Partial planning keeps the canonical `PlannerResult.unresolved_work` unchanged and selects only a dependency-closed curd set. A changed spec, scope, or plan needs a new bound selection.

For a fresh run, add `--first-dispatch isolated` to that check if the host supplies a Git worktree per curd. Use `--first-dispatch serial` for one checkout. The JSON lists the first eligible curds in `ready` and gives a reason for each curd in `waiting`. This is a preview, not permission or proof of a start. Do not launch the list yourself. Let `execute_bound_plan` schedule the selected work. Observe actual starts at the writer: a journal start can precede a failed checkout. The preview refuses an existing run; use the ordinary check for a resume.

Runner setup remains a separate, bounded host authority. Retain an explicit response to exact authorization limits, then run only an allowed command against an allowed fixture path. Pass the retained authorization, response, and successful setup evidence references to `execute_bound_plan`. Setup authority cannot clear a feature hold or authorize feature writes.

Linear plans dispatch selected curds through `workflow.cook`. Fan topology routes through `preparation.fan_execute.execute_fan` and `run_fan`. The returned `CookExecutionOutcome` reports completed curds, unchanged remainder, the fan next step, and remediation state references. Neither route needs a preparation or acceptance CLI command.
