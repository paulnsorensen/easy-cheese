# Entry intent: choose the owner

Use this read-only policy for `/cheese` and for a **new user request** that does not clearly fit the named skill.
A clear fit stays direct. On a mismatch, consult this file once, not the router.
Classify the requested outcome from the whole message and available evidence, not the slash command alone.

- Name the owner and deciding signal. When gates allow, dispatch **this turn**, not just a suggestion.
  One redirect only: the receiver starts its own procedure, never sends the request back for routing.
  If unavailable, say so, give the invocation and stop. Do not do its work.
- Pass the original request, scope, decisions, exclusions, amendments, evidence, context and validated handoff unchanged in meaning.
  Carry approval (or its absence), flags and limits, including `--safe`, review-only and publication stops.
  Preserve flag meanings, not just spellings. Never infer consent, invent a chained caller or grant new permissions.
  With `--safe` and no equivalent gate at the target (e.g. Melt), use the [handoff gate](handoff-gate.md) and wait for selection before redirecting. Do not pass unsupported flags.
- Entry routing does not replace preparation, validation, safety gates, stops or typed phase transitions.
  Do not reclassify active work: internal Culture reasoning, Mold Diagnose, sidechain research, worker or taste-test assignments, Press corrections and re-review stay with their callers.
  Only `/cheese` runs the router flow and emits its receipt.

## Shape index

| Intent | Requested outcome | Target |
| --- | --- | --- |
| rubber-duck | Talk it through, no-write discussion, or vague idea with no settled part | `/culture` |
| research | Gather or compare evidence from docs, web, repositories or local code | `/briesearch` |
| mold | Write a spec or design; settle an open high-leverage design | `/mold` |
| cook | Implement a known fix, feature or selected plan | `/cook` |
| prototype | Build a rough version and iterate | `/cook --prototype` |
| debug | Diagnose a failure or fix a bug whose cause is unknown | `/pasteurize` |
| affinage | — | `/affinage` |
| melt | Resolve active local Git conflicts, e.g. during rebase or cherry-pick | `/melt` |
| age | Fresh review | `/age` |
| age-then-cure | Fresh review **and** fixes | `/age` first |
| cure | Apply existing findings | `/cure` |
| press | Manually harden tests or rerun adversarial testing | `/press` (tests only) |
| plate | Commit, publish, open/update a PR or manage a PR stack | `/plate` |
| inspect | Read PR or stack status, checks or metadata only | Read-only GitHub capability (e.g. `gh`), not publication |
| hard-cheese | Check the author's understanding; `/cheese --hard` alone | `/hard-cheese` |
| wheypoint | Save a checkpoint or handoff | `/wheypoint` |
| continue | Resume a saved handoff | [Resolver and integrity gates](continue-resume.md), then validated next phase |
| ultracook (retired) | Compatibility invocation | `/cook` |
| clarify | Missing or conflicting evidence prevents a choice | One targeted question |

For PR actions, check Affinage before defaulting to review.
A pipeline's `--hard` travels to Plate; it does not start a standalone quiz.
Resume is not a request to write another note. Do not infer a next phase or change a typed handoff.

### rubber-duck (`/culture`) or research (`/briesearch`)

“Help me think through these bugs” is discussion. With “just talk” or “no writes”, do not build, fix, write a spec or offer a trial.
A vague idea stays with Culture even on leverage. Do not offer a spec or mini-spec until a part is settled.
A specific evidence question (“is this library maintained?”) goes to Briesearch even without the word “research”.
An internal lookup (`invocation: sidechain`) returns to its caller; it is not a new research request.

### cook (`/cook`) or mold (`/mold`)

Decide ownership **before** testing readiness:

- A request to build the plan settled in conversation or a validated handoff selects it, including a clear amendment.
  Route to Cook even on leverage. Keep the selection through any silent Mold preparation and validation. No recap or second vote.
- A request for a plan or spec goes to Mold, not execution. For a new feature with design still open, check [`routing-policy.md`](routing-policy.md) § Leverage triggers.
  Downgrade to `mold` only when a leverage trigger fires. Missing written acceptance criteria is not a mold signal on its own.
  **Any leverage trigger fires:** send the ids to Mold in user mode.
- Cook owns standalone eligibility: [`../../cook/SKILL.md`](../../cook/SKILL.md) section Standalone fast-path.
  Do not restate the check here. A `mold` intent skips it.
  For nontrivial builds without a clear plan, Mold recommends one plan and waits once before implementation, even after long discussion.
  A path, saved draft or `--auto` alone grants no approval. Keep holds; ask only about a consequential gap or changed scope, risk or contract outside the request.

### prototype (`/cook --prototype`)

**Explicit request.** Route a request to build and iterate straight to `/cook --prototype`, without asking again.
Respect live limits and `--safe`. A request for a spec or design goes to Mold even if it mentions a prototype.

| Signal | Example |
| --- | --- |
| "prototype" / "spike" / "hack up" verb on an idea | "here's this idea, can you go prototype it for me?" |
| Asks for a rough version to iterate on | "build a rough version and we'll keep refining it" |
| "Try it and see" framing | "let's just try a CLI flag for this and see how it feels" |

A fired leverage trigger does not block this intent.
The loop announces the trigger and stabilize routes to `/mold` before any review or publication.
Cook keeps the code unless the user chooses discard. Mold's isolated Prototype Cycle instead discards its code.

**Inferred opportunity.** Cheese makes the offer before dispatch. The silent Culture pass never asks.
Offer a trial only if the request already shows a consequential choice that one small, reversible trial can settle more cheaply than discussion or lookup.
Examples include CLI feel, comparing two layouts on one screen, or testing feasibility on representative input.
Do not add a menu to routine work. If the question is still vague, let user-facing Culture weigh the evidence first.

Name the uncertainty, smallest trial, stopping point and retained code. Ask conversationally:
“Can the parser handle mixed dates? Cook can try one mixed-date file and stop after reporting which rows failed. The code stays unless you discard it. Want to try that?”
Print `target=clarify` in the offer turn's routing receipt. Wait for a clear yes before dispatching Cook or starting the trial. Clarify an ambiguous reply.
After no, dispatch the normal route for the request. Do not offer again unless the user reopens it.
Reclassify changed intent. On yes, pass the question, agreed scope, evidence available and needed, and stopping point to `/cook --prototype`.

### debug (`/pasteurize`)

A stack trace, failing test or reproduction can identify a symptom without proving the cause.
Route diagnosis or an unknown-cause fix to Pasteurize, not to design or implementation.
For diagnosis only, pass that limit through: report cause evidence and stop without writing a test or applying a fix.
Reserve `mode: investigate` for the reproduction-only sidechain.
A known correction to implement goes to Cook.

### affinage (`/affinage`)

Match this shape before the generic pull request rules below.
Act on existing feedback, failing CI or conflicts on a pull request → `affinage`.
Pass the PR number or URL, otherwise use the current branch. Do not transfer another skill's `--auto` into permission to act or post.
Never create `handoff_context` to imply a prior review.
A local conflict is Melt's work. A status lookup is not a request to act.

### age (`/age`)

A bare PR reference, diff review, “safe to merge?” or “find bugs” in a branch, range or path asks for a fresh assessment.
An ordinary review keeps Age's selection and publication rules. Explicit review-only or report-only stops before fixes and publication.
For “review and fix”, pass both steps and any selection to Age; Age hands eligible fixes to Cure.
Do not start a review just because the request mentions a PR or a report.

### cure (`/cure`)

“Apply findings 1 and 3” uses the existing report, pasted findings or identified CI findings directly.
Preserve the picks. If the source is missing, ask for it, not a fresh review.
Cure validates what still applies. Routing does not authorize publication.

## Disambiguation and confidence

1. **Requested action wins.** Respect explicit limits. A fitting command or resolved reference raises confidence one step but cannot override the request.
2. **Use context.** Competing signals or a contradiction lower confidence one step. A clear amendment replaces the old term.
3. **Lowest leverage wins.** For an otherwise eligible small change: Missing acceptance criteria is a mini-spec, not a mold.
4. **If still tied, clarify.** Dispatch at `medium` or `high`, subject to gates. At `low` or with a missing required source, resolve only the gap.
   Ask one question. Re-enter this decision with the answer, not another routing hop.

## Examples

| Request | Intent | Reason |
| --- | --- | --- |
| `add dark mode to the web client` | cook | No trigger; preparation depends on the plan |
| `add SSO login to the web client` | mold | `auth` fires and the design is open |
| `/culture build the SSO plan we chose, except defer mobile` | cook | Selected plan with amendment |
| `/cook fix this crash; cause unknown` | debug | Diagnosis needed |
| `/mold help me think about splitting orders, no writes` | rubber-duck | Discussion only |
| `respond to the review comments on PR#142` | affinage | Existing feedback |
| `/age apply the supplied findings only` | cure | No new review |
| `/age harden the tests for this change` | press | Manual test pass |
| `commit this but do not push` | plate | Commit only |
