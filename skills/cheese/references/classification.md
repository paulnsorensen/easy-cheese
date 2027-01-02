# Classification reference

Intent shapes for `/cheese`, with the signals that drive each one and the disambiguation rules that resolve ambiguity.

## Clarity check (implementation intents)

For a `cook` intent, classification feeds Cook's fast-path check.
This check drives the three-tier escalation in `skills/cheese/SKILL.md`.
A `mold` intent skips this check and reaches `/mold`'s user mode.

Use `clarify` only for the tier-3 path.
Use it when the fast-path check fails before and after tier 2.
Also use it when intent confidence stays below `medium` after the silent Culture pass.

Every other intent bypasses the clarity check and dispatches directly.
The `ultracook` compatibility invocation resolves to `/cook` without the clarity check.
A `prototype` intent also bypasses the clarity check, because its loop settles the shape with the user.

## Shape index

| Intent | Pre-step | Target |
| --- | --- | --- |
| clarify | one host-routed question | re-enter `/cheese` |
| setup | — | `/easy-cheese-setup check` or `/easy-cheese-setup update` |
| research | — | `/briesearch` |
| rubber-duck | — | `/culture` (no-writes opt-out, think-it-through ask, or a vague idea with no settled part) |
| mold | optional `/briesearch` | `/mold` → `/cook` |
| cook | — | `/cook --auto` (default — runs Cook's Press loop, then propagates through `/age → /cure → /plate`) |
| prototype | — | `/cook --prototype` (steered loop; stabilize resumes the normal chain) |
| debug | — | `/pasteurize --auto` (default) → `/cook --auto` |
| affinage | — | `/affinage` |
| age | — | `/age` |
| age-then-cure | — | `/age` → `/cure` |
| ultracook (retired) | — | `/cook` (compatibility redirect) |
| plate | — | `/plate` |

## Signal table

### setup

Match the exact commands `/cheese doctor` and `/cheese update` before single-word clarification.
Allow `--offline` and the normal `--safe` gate. Do not accept `--apply`.
A request like “update the parser” is not an installation check.

### clarify

Use when classification confidence falls below `medium`, or critical facts are missing.

| Signal | Example |
| --- | --- |
| `$ARGUMENTS` is empty or an unrecognized single word | `/cheese`, `/cheese help` |
| Pronoun-only reference with no recent context | "fix it", "review that" |
| Two strong but conflicting signals | spec path **and** PR url in one prompt |
| Mentioned file/spec/slug does not exist | path that fails a bounded file read |

Ask one question. Re-enter `/cheese` with the answer.

### research (`/briesearch`)

External-evidence questions where the answer is not in the working tree.

| Signal | Example |
| --- | --- |
| Names a library / framework / API / CLI | "what does the Stripe SDK do for idempotency keys" |
| Comparison or recommendation question | "best rate limiter library", "compare X vs Y" |
| Asks about current vendor state | "is library X still maintained" |
| "Before I implement…" framing | "before I implement, what's the right approach" |

Defer to `/briesearch` even when the user did not say "research" — the router's job is to recognise the shape.

### rubber-duck (`/culture`)

The user has explicitly requested discussion without production writes, code, or pull requests, has asked to think through a problem before fixing it, or brings a vague idea with no settled part.
A request to fix or diagnose does not enter this path.
For all other cases, `/culture` runs silently during step 1 of `/cheese`.

| Signal | Example |
| --- | --- |
| "no writes" / "just thinking" / "rubber duck this" / "let's just talk about X" | "let's rubber-duck whether to split this slice — don't write anything" |
| Explicit "discuss only" framing | "I want to think about this with you before we touch code" |
| Asks to think through a problem | "these bugs feel connected", "help me think through this problem", "I want to understand before fixing" |
| A vague idea: the user cannot yet say what should change | "the month-end file needs a rethink; I am not sure yet what should change" |

Discussion only or no writes wins over a build or debug signal. Do not offer or start a trial while that limit holds.
Otherwise a request to fix or diagnose ("fix these", a stack trace, a failing test) stays on `/pasteurize`.

A vague idea goes to `/culture` even when a leverage trigger fires, because Mold starts only when enough is known.
While the user has not said that a part is settled, the route and the dispatch do not offer or start a written spec or a mini-spec.
Once a part is settled, `/culture` hands it to `/cook`, or to `/mold` when a shape is still open.

`/culture` is otherwise the agent's internal-thinking skill — invoked silently by `/cheese` (and other workflow skills) to model the problem before dispatching. Route to it as a user-facing target only when a rubber-duck signal is present.

### mold (`/mold`)

High-leverage work where the user must steer the design, or an explicit ask for a spec.

| Signal | Example |
| --- | --- |
| Any leverage trigger fires (see [`routing-policy.md`](routing-policy.md) § Leverage triggers) | "a new authn flow across web + worker" (`auth`, `cross-slice-dep`) |
| Asks for a spec, plan, or design doc | "shape this into a spec", "design X" |
| Issue reference whose body is itself a fuzzy idea | `#87` with "we should support…" body |

A feature description without acceptance criteria is not a mold signal on its own. When no trigger fires, it is a `cook` intent that tier 1 turns into a mini-spec.

Optional pre-step: route `/briesearch` first when the user calls out external evidence as missing.

### cook (`/cook`)

Clear, scoped implementation request that passes Cook's standalone fast-path check.

`/cook` owns that check. Read it at [`../../cook/SKILL.md`](../../cook/SKILL.md) section Standalone fast-path.
Do not restate the check here. The signals below only recognize the shape.

| Signal | Example |
| --- | --- |
| Spec path under `.cheese/specs/` | `.cheese/specs/dark-mode.md` |
| Single-file fix with named function or test | "make `tail` count bytes correctly when no trailing newline" |
| A request that passes Cook's standalone fast-path check | the check in `skills/cook/SKILL.md` |

Downgrade to `mold` only when a leverage trigger fires. A borderline check with zero fired triggers is a tier-1 mini-spec, not a mold.

Before a tier-1 `cook` dispatch, run the specification discovery check in `skills/cheese/references/escalation.md`.
Reuse a matching specification instead of writing a duplicate.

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
Symptom-driven work with no confirmed cause. The user expects a code-level fix.

| Signal | Example |
| --- | --- |
| Stack trace pasted in `$ARGUMENTS` | `TypeError: ...` block |
| Failing test name or output | "test_foo_handles_empty fails on main" |
| Reproduction steps without a stated cause | "open page, click X, see 500" |
| "Why is X broken" / "what's wrong with Y" framing | — |
| Visual / behavioural bug with a clear repro | "flash of white between two clips" with a file path |

Route to `/pasteurize` to identify the cause, add a regression test, and apply the minimum fix.
`/pasteurize` then hands off through `/cook` (with its Press loop), `/age`, and `/cure`.
When the cause and a single-file fix are clear, route directly to `/cook`.
Route a debug signal to `/culture` only when the user requests no writes.

### affinage (`/affinage`)

Requests about the review feedback that a pull request already carries.
Match this shape before the generic pull request rules below.

| Signal | Example |
| --- | --- |
| Asks to answer or act on review comments | "respond to the PR comments", "handle the review feedback" |
| Names failing CI on an open pull request | "fix the failing build on PR#142" |
| Names merge conflicts on an open pull request | "resolve the conflicts and reply" |

`/affinage` triages the existing comments, the failing checks, and the conflicts.
It accepts a pull request number or a full GitHub pull request URL.
It uses the current branch when the input names no pull request.
Route to `/age` instead when the user wants a fresh review of the diff.

### age (`/age`)

Review-only requests against a diff, branch, PR, or scoped path.
A pull request reference with no review-feedback signal belongs here, not to `affinage`.

| Signal | Example |
| --- | --- |
| PR reference (`PR#142`, GitHub PR URL) | — |
| File path or glob with review verb | "review `src/auth/**`", "check `login.ts`" |
| "Is this safe to merge" / "find bugs" / "review this" | — |
| Commit ref / branch range | `main..HEAD`, `<sha>...HEAD` |

`/age` writes a report; it does not fix. `/cheese` does not pre-bind `/cure` unless the user asked for fixes.

### age-then-cure (`/age` → `/cure`)

Review request that explicitly asks for fixes too.

| Signal | Example |
| --- | --- |
| "Review and fix" / "find and fix" | — |
| Existing `.cheese/age/<slug>.md` plus "act on the findings" | `/cure` may be the direct target if the report is fresh |
| CI failure with multiple unrelated findings | route to `/age` first to scope, then `/cure` |

If a fresh `.cheese/age/<slug>.md` already exists and the user only wants fixes, target `/cure <slug>` directly without re-running `/age`.

### plate (`/plate`)

Use for staging and committing, opening or updating an ordinary PR, or creating, syncing, or submitting a PR stack. A direct new-PR request routes here; `/plate` owns the explicit-choice and review-shape topology policy.

## Disambiguation rules

When two intents are plausible, apply in order:

1. **Explicit verb wins.** "Review" → `age`. "Fix" → `cook` or `cure`. "Design" → `mold`. "Prototype" or "spike" → `prototype`. "Commit", "publish", or "stack PRs" → `plate`. "Respond to comments" or "fix the build" on a pull request → `affinage`.
2. **Strongest signal wins.** A spec path beats free text. A stack trace beats a feature description. A PR URL beats a path glob.
3. **Lowest leverage wins.** Prefer `cook` over `mold` unless a leverage trigger fires. Missing acceptance criteria is a mini-spec, not a mold. Prefer `culture` over `mold` only when the user opted out of writes or no part of the idea is settled yet.
4. **If still tied, clarify.** Ask one question; do not guess.

## Confidence cues

| Cue | Effect on confidence |
| --- | --- |
| Path / slug / PR URL resolves cleanly | +1 step (toward `high`) |
| User uses an explicit cheese verb (`mold`, `cook`, `age`, `cure`, `culture`, `briesearch`, `plate`) | +1 step |
| Two competing signals of similar strength | -1 step |
| Referenced artifact does not exist on disk | downgrade to `clarify` |
| Recent context contradicts the new signal | -1 step, lean on the question pattern in `coherence-check.md` |

## Examples

| `$ARGUMENTS` | Intent | Reason |
| --- | --- | --- |
| `.cheese/specs/dark-mode.md` | cook | spec path resolves; fast-path obvious |
| `add dark mode to the web client` | cook | feature scope, zero triggers fire; tier 1 mints a mini-spec, then dispatches Cook in the same turn |
| `add SSO login to the web client` | mold | `auth` fires; user steers the design |
| `here's an idea for a tag filter, go prototype it` | prototype | prototype verb; the user refines the build round by round |
| `PR#142` | age | PR reference, no fix verb |
| `respond to the review comments on PR#142` | affinage | review-feedback verb on a pull request |
| `fix the failing build on PR#142` | affinage | failing checks on an open pull request |
| `review and fix the high-severity items in PR#142` | age-then-cure | review verb + fix verb + PR ref |
| stack trace pasted | debug | trace present, cause not stated |
| `what's the best rate limiter library for fastify` | research | external library question |
| `help me think about splitting orders into a sub-slice — don't write anything yet` | rubber-duck | explicit no-writes opt-out |
| `help me think about splitting orders into a sub-slice` | mold | `new-slice` fires; agent thinks via `/culture` internally, then routes to `/mold` |
| `the month-end sales file needs a rethink; I am not sure yet what should change` | rubber-duck | vague idea, no settled part; Mold needs a known goal |
| `commit this but do not push` | plate | commit-only transaction |
| `open a PR` | plate | publication request; plate resolves topology from explicit choice and review shape |
| `/cheese` | clarify | empty input; ask what they want |
| `make the cli help flag respect NO_COLOR` | cook | scoped, single-flag, verifiable |
