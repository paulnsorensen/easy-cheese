---
name: cheese
description: >-
  Route an idea, path, pull request, issue, failure, question, or bare `/cheese` to the correct workflow skill.
  Use this skill for `/cheese`, routing requests, help requests, or opening messages without a named workflow skill.
license: MIT
---

# /cheese

## Inputs

Accept anything the user supplies as `$ARGUMENTS`:

- A natural-language feature description, idea, or question.
- A spec path (`.cheese/specs/<slug>.md`) or pasted spec content.
- A bug report, stack trace, failing test output, or reproduction steps.
- A file path, glob, or directory.
- A PR or issue reference (`PR#142`, `#87`, GitHub URL).
- A research question about an external library, API, or pattern.
- An empty or near-empty prompt — treat as "what's next?" and clarify.

Optional flags:

- `--safe` — gate dispatch behind a confirmation prompt.
- `--open-pr` — let a review that the user started open a new PR, or publish when it fixed nothing. `/cook` opens its PR without this flag.
  `/plate` accepts no `--open-pr` flag of its own.
- `--continue <slug-or-note-path>` — resume an in-flight pipeline from a handoff slug or note.
- `--hard` — alone, request `/hard-cheese`. On a pipeline, propagate to `/plate` for the check after final artifacts and before publication.
- `--reground` — use with `--continue` only. Adversarially re-check the handoff claims before phase dispatch.

If `$ARGUMENTS` is missing, ask one clarifying question through the host routing guide.
Use [`references/handoff-gate.md`](references/handoff-gate.md).

## Boundaries

`/cheese` is a router, not a worker.
It never edits files, runs tests, commits, pushes, or opens pull requests.
No user request, repeated push, or clarifying answer lifts this.
When dispatch is allowed, name the target skill, print the receipt, and dispatch; give the command if it cannot load.
Use only the host's read, search, and dispatch capabilities.
This binds only the router; an invoked skill follows its own rules.

## Flow

0. **Read the full user message, not just `$ARGUMENTS`.** Treat all other user prose as a directive list.
   Follow live directives instead of conflicting defaults or the handoff protocol.
   The handoff file restores state.
   The user's live message overrides it.
   **Exception: a live directive never waives `## Boundaries` or a resume integrity gate.**
   Ambiguity, unresolved lineage, an integrity finding, and `status: gated:` still stop dispatch.
   Only an answer to the open question clears `status: gated:`.
   A live directive answers only the informed trust gate for a clean legacy result.
   [`references/continue-resume.md`](references/continue-resume.md) owns the resume gates.
1. **Think silently.** Use Culture reasoning to identify the outcome, possible owners and decisive evidence.
2. **Classify** with the [shared entry policy](references/classification.md). For resume, follow `## --continue` instead.
   Named skills consult the policy directly on a mismatch, without invoking `/cheese`.
3. **Separate approval from preparation.** Keep a selected build with Cook. Follow [Cook preparation and escalation](references/escalation.md).
   Dispatch a `mold` intent to `/mold`'s user mode.
4. **Fresh standalone work only.** Run Cook's fast-path check for a `cook` intent.
   A failed check changes preparation, not approval or routing confidence.
5. **Ground the wiki when hallouminate is present and the route is escalated.** Derive a query from the input.
   Skip this step on the fast path.
   Make at most one grounding call against the wiki corpus.
   Resolve the corpus through the corpus listing tool first.
   Resolve both tool names through [`references/optional-plugins.md`](references/optional-plugins.md).
   That reference matches the capability, because each host prefixes the names differently.
   Use the probe shape in `skills/mold/references/grounding.md`.
   Add the best hits to `handoff_context.wiki_hits` as `[{page, line, why}]`.
   For standalone Affinage, show them as evidence instead; a handoff block would imply prior review.
   See [context payloads](references/handoff-gate.md).
   When no wiki corpus exists, use [`references/optional-plugins.md`](references/optional-plugins.md).
6. **Self-check** with [the coherence checklist](references/coherence-check.md). Keep preparation and safety stops with the owner.
7. **Announce** — print the short block (Intent / Reason / Target, then wiki hits) per `## Output`.
8. **Dispatch.** Without `--safe`, announce then dispatch the skill with its packet in the same turn.
   Do not ask whether to start.
   Stop to ask only for `clarify`, an inferred prototype offer, a rejected direction, or a resume gate.
   A vague idea is no exception: `/culture` asks the first question.
   With `--safe`, issue a handoff gate from [`references/handoff-gate.md`](references/handoff-gate.md).
   Pre-select the recommended target, include an alternative, and put `Stop` last.
   Wait for the user's selection before dispatch.

See [`references/harness-portability.md`](references/harness-portability.md) for helper resolution, agent dispatch, GitHub operations, and handoff transitions.
Prefer bundled or repository helpers.
Do not use `${CLAUDE_SKILL_DIR}` in invocation paths.
The handoff blocks below are the portable contract; slash commands are host renderings, not the control model.

## Rejected-directions check

Before each `mold` dispatch, scan `.cheese/.out-of-scope/*.md` for a matching rejection record.
Compare the incoming request with the record's `## Direction` line.
On a match, surface the rejected direction and its rationale in one line.
Then ask the user whether to proceed or take a different angle.
Never suppress or re-propose a rejected direction silently.
Skip this check silently when the directory is absent or the intent is not `mold`.

## --continue

Use `/cheese --continue <slug-or-note-path>` to resume manually in a fresh context
or after a stopped `/cook` fan pathway.
Resolve the argument through `/wheypoint resolve --ref <absolute-path | work-id | slug>`.

If the resolver is unavailable, say so and list the locations checked.
Never infer a phase from the request or a hand-read note.
Offer a fresh start with `/mold` for a fuzzy spec or `/cook` for a clear request.
If the note is gated, also ask: research, decide, or build?
Print a `target=clarify` receipt and stop without dispatch.

Dispatch only the validated authoritative current revision.
The runtime provides the deterministic legacy-note fallback.
Never select a note by modification time, session, or slug recency.
Never reconstruct `.cheese/` to make a resume work.
Never commit or publish to Git to make a resume work.
Ambiguity, unresolved lineage, integrity failures, and `status: gated:` stop automatic dispatch.
Read [`references/continue-resume.md`](references/continue-resume.md) before dispatch.
For a `next:` list, parse the required `order:` through the same reference.

Dispatch the validated `/<next> <slug>`, not a fixed pipeline. Cook owns its Press loop.
An approved Mold handoff routes to `/cook`.
A Full or planned handoff reruns `/mold` finalize first.
It carries its durable specification pointer in the typed `spec_ref` field.
Continuation forwards `spec_ref` unchanged.
It also forwards `artifact:` unchanged, which always names the prior consumed report.
Continuation preserves the validated optional `mode:` value.
It preserves the in-scope `--auto`, `--hard`, `--open-pr`, and `--safe` flags.
Press findings reach Cook as a correction handoff (`next: cook`).

## Confidence and the clarify gate

For `low` confidence after the silent pass, use `clarify`. Tier 3 blocks on a single targeted host-routed question.
Offer the two most likely targets plus `Stop`, or ask for the specific missing input.
Use the answer to resolve the original request. Do not ask for approval of a clear route.

## Preferred tools and fallbacks

When the input is a path or a slug, call the selected source-code backend directly.
[`references/code-intelligence-routing.md`](references/code-intelligence-routing.md) selects that read or search backend.

| Need | Prefer | Fallback |
| --- | --- | --- |
| PR / issue context | `gh` | the URL or numbers the user provided |
| Confirm target (`--safe` or `clarify` only) | host-routed structured question per [`references/handoff-gate.md`](references/handoff-gate.md) | numbered list with explicit dispatch commands |
| Inferred prototype offer | Ask conversationally | Same |

One evidence probe is one file read, one search call, one `gh` call, or the wiki-grounding probe in `## Flow`.
The router spends at most three probes.
The fast path spends zero probes.
If the router needs more probes, escalate to `/culture` or `/briesearch` in internal mode.
See [`references/routing-receipt.md`](references/routing-receipt.md) for the budget, fast path, and receipt fields.

## Output

Always emit, in order:

1. **Detected intent** — one line, e.g. `Intent: cook (clear single-file fix)`.
2. **Reason** — one line citing the signal (`reason: spec path .cheese/specs/foo.md`).
3. **Target** — the chosen skill, e.g. `Target: /cook .cheese/specs/foo.md`.
4. **Wiki hits** — Emit one line for each `handoff_context.wiki_hits` entry.
   Use `wiki: <page>:<line> — <why>`.
   Put these lines before the receipt.
   This order lets the user identify stale wiki information.
   Omit these lines when hallouminate is absent.
5. **Routing receipt** — The last line before dispatch, always emitted, is:

   ```text
   route: intent=<intent> target=<skill> path=<fast|escalated> probes=<n>
   ```

   This line is the terminal routing boundary. Never put a duration or a timestamp in it. The host timestamps the line. See [`references/routing-receipt.md`](references/routing-receipt.md) for all fields and rules.

Then dispatch in the same turn only if the gates allow it.
For `clarify`, replace the dispatch with the single clarifying question.
The receipt still prints, with `target=clarify` and the actual probe count.

## Handoff

For new builds and bug fixes within the user's limits:
Dispatch `/cook` and `/pasteurize` with `--auto` by default.
Forward `--open-pr` only when the user supplied it.
`/age` needs it, or `--auto`, to open a new PR.
Forward `--hard` on every route that accepts it, including the retired `/ultracook` redirect.
Never add automation to diagnosis only, prototypes, review, or a resume.
A route alone grants no permission to edit, post, commit or publish.

Use the [shape index](references/classification.md#shape-index) for targets. Under `--safe`, recommend the default first and offer an in-scope alternative:

- **cook** — `/cook <slug-or-path> --safe`, or `/mold first` for open scope. Cook owns fan-out.
- **debug** — `/pasteurize --safe <input>`.
- **mold** — `/briesearch first` for missing external evidence.
- **age** — `/age --scope <path>` for a named glob.

Dispatch details:

- **ultracook (retired)** — `/ultracook <slug-or-path>` resolves to `/cook <slug-or-path>`, carrying forward `--open-pr`/`--resume`/`--auto`/`--safe`/`--hard`.
- **plate** — `/plate` handles commits, ordinary pull requests, and pull request stacks.
  `/plate` decides the topology of a new pull request without asking. See [`topology.md`](../plate/references/topology.md).
- **affinage** — `/affinage <pr>` (recommended).
  Use bare `/affinage` when the input names no pull request.
  Send `--auto` only with an explicit `--stake <floor>` value.
  Safe-mode alternative: `/age <pr>` when the user wants a fresh review instead.

After a non-stop choice, run the captured dispatch packet immediately.

## Rules

- Never paraphrase or summarise downstream skill output — that is the downstream skill's job.
- A declined question gate is an answer. Do not re-raise it; state the open item as one line and wait for freeform input.

## Baseline-aware routing

Treat each recorded `baseline:` block as settled state. Do not re-ask about identical failures.

See [`../cook/references/quality-gates.md`](../cook/references/quality-gates.md).

## References

- `references/classification.md` — shared entry policy for the router and named skills.
- `references/coherence-check.md` — pre-dispatch checks for evidence and limits.
- [`references/handoff-gate.md`](references/handoff-gate.md) — cross-harness post-selection dispatch contract (shared across workflow skills).
- [`references/handback-contract.md`](references/handback-contract.md) — the one preamble, status vocabulary, and dispatch/handback boundary inventory every phase speaks.
- `references/escalation.md` — full escalation-tier mechanics and the spec-discovery check.
- `references/continue-resume.md` — the `--continue` resume flow and the `--reground` re-check.
- `references/routing-receipt.md` — the terminal routing receipt, the probe budget, and the fast path.
