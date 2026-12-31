---
name: culture
description: Models problems and trade-offs without writing code or specifications. Use when a workflow needs silent reasoning, or the user asks for "/culture", "no writes", "rubber-duck this", or "these bugs feel connected".
license: MIT
---

# /culture

For new requests beyond discussion (e.g. implementing a settled plan) or with unclear ownership, follow [entry routing](../cheese/references/classification.md) once.

1. **Internal mode (default).** When another skill asks for a thinking pass, run the Flow silently. Return the decision and ledger. For Cheese tier 2, the synthesis goes in the mini-spec's `## Provenance`.
2. **User-facing mode.** For “just talk”, “no writes”, a vague idea with no settled part or a question Mold returned, keep the discussion open until the user ends it.

## Conversational navigation (prototype)

Inside a user-facing session, the user steers problem levels by ordinary conversation; this navigation supplements the Flow below.
Suggest a change of altitude when evidence shows a pattern or a gap between behavior and goals; state the interpretation and stay within the agreed evidence scope.
A suggestion does not authorize a broad audit or a downstream transition.
Read [Problem altitudes](references/problem-altitudes.md) when moving between levels, testing shared causes, or drawing relationships; internal mode never loads it.
For behavioral evaluation, use [the pressure scenarios](references/problem-altitudes-evals.md).

## Invariant

An explicit no-write limit overrides every persistence step below: keep the ledger in chat and skip the wheypoint.
`/culture` writes no production code and no spec, and does not commit changes, open PRs, or mutate project state. In **user-facing mode** it writes only knowledge: the `## Record ledger` entries, and one `/wheypoint` at session end (`## Handoff slug`), never during the dialogue. The user declares the session over — the agent never declares convergence on the user's behalf; it may ask whether the thread feels settled. In **internal mode** it writes nothing at all and hands its ledger back to the caller. Work leaves a user-facing session only through `## Handoff`.

## Flow

Both modes share this reasoning loop.

1. Restate the question or tension in one sentence. If the question rests on a false premise or a loaded assumption, name it.
2. Identify assumptions, constraints, and decision criteria. Then list each thing that must be true for you to verify the claim and the behavior 100%, in the `Proof:` block of [`../cheese/references/verification-conditions.md`](../cheese/references/verification-conditions.md). User-facing mode shows the block before it recommends a direction: no block, no recommendation. Internal mode returns it with the decision.
3. Explore trade-offs and likely blast radius. When the trade-off hinges on "what does this touch", run a read-only shape check on the candidate seam (procedure: `../mold/references/shape-check.md`) and label each option `[low | medium | high blast radius]`. Culture stops at the verdict and never drafts signatures. Steelman the rejected option before settling on a recommendation.
4. Gather evidence to the depth the question needs. Start with a light wiki probe — is this already decided or already known? — per the detect-and-degrade contract in [`../cheese/references/optional-plugins.md`](../cheese/references/optional-plugins.md). In internal mode make at most one `ground` call and do no deep research, so the calling skill stays fast. In user-facing mode investigate as deeply as useful: dispatch the read-only `explorer` agent for code grounding and take back its digest; when that agent is unavailable, call the selected source-code backends directly.
5. Decide the next move. In internal mode, never prompt. Return one recommendation and stop. In user-facing mode, render a compact summary, the `Ideas / Decisions / Info` ledger, and confidence-tagged open questions (`certain | speculating | don't know`), then either recommend a downstream skill per `## Handoff` or carry the thread forward. Once the user calls the thread over, flush the ledger, then end the session by writing the wheypoint, whose `next:` records where the modeling landed.

Asking the user is the point: every consequential fork is theirs to decide, surfaced as a choice rather than settled for them. A fork is consequential when it is a question at the setting in force; work `../cheese/references/leverage-scale.md` by hand per `references/choice-scale.md`. Every other choice is `[AGENT-DECIDED]` with a vetoable alternative. Depth informs each question; it never substitutes for asking it. In user-facing mode, raise forks conversationally in the dialogue; reserve structured question tools for the end-of-session handoff gate. Never bundle multiple consequential forks into one prompt.

## Record ledger

Thinking is worth keeping. Each user-facing round prints an `Ideas / Decisions / Info` ledger and the `Lead:` line beside the open questions, and every entry lands in the durable knowledge lane, never in code:

| Kind | What qualifies | Target with hallouminate | Fallback without it |
| --- | --- | --- | --- |
| Decision | a fork the user settled that had a real rejected alternative | an ADR under `adr/` in `repo:<repo>:wiki`, in the format and resolution of [`../mold/references/adr.md`](../mold/references/adr.md) | `docs/adr/<slug>-NNN.md` |
| Idea | a direction worth revisiting that nobody committed to | `ideas/<slug>.md` in the wiki | `docs/culture/<slug>.md` § Ideas |
| Info | a fact, constraint, or gotcha learned mid-dialogue | fold into the wiki page it extends (`ground` → `read_markdown` → `add_markdown { overwrite: true }`); a new page only when nothing fits | `docs/culture/<slug>.md` § Info |

Resolve the target the way `adr_target()` does: shape-match the current repo's `repo:<repo>:wiki` corpus, never a literal name; when hallouminate is absent, write the tracked fallback and say so in one loud line. Write an entry the moment the user says `record that`, `note that`, or `remember that`; flush the rest once the user calls the thread over, before the wheypoint, which then links each record under its artifacts. Never record a passing thought the user did not settle or ask to keep — those stay in the wheypoint. Internal mode writes nothing: it returns the ledger inside its decision so the calling skill persists it (Mold's Curdle turns decisions into ADRs; a mini-spec cites them under `## Provenance`).

## Preferred tools and fallbacks

Call source-code search and read backends directly according to [`code-intelligence-routing.md`](../cheese/references/code-intelligence-routing.md). Blast-radius reads use semantic caller search plus a read-only dependency/shape check when the backend offers one.

Beyond source-code routing there are culture-specific tools:

| Need | Prefer | Fallback |
| --- | --- | --- |
| Visualizing diffs or examples | `delta` | plain `git diff` |
| External sanity check | `/briesearch` | clearly mark as an assumption |
| Wiki grounding (evidence step, ≤1 `ground` in internal mode) | `mcp__hallouminate__list_corpora` + `mcp__hallouminate__ground` on `repo:<repo>:wiki` — see [`../cheese/references/optional-plugins.md`](../cheese/references/optional-plugins.md) | skip; note the absence once; cap at `speculating` when design rationale is central |

Missing optional tools should not interrupt the conversation.

## Handoff slug
Unless writes are forbidden, end each user-facing session with a durable wheypoint so the user can resume. Invoke `/wheypoint <focus>`; its `SKILL.md` owns the slug contract, compaction, and secret redaction.

Culture-relevant `next:` values: `culture` or `hold` to resume the modeling in a later session (defer convergence), `mold` (known goal, open shape: route to spec), `cook` (clear ask, route to implementation), or `done` when the user judges the thread genuinely closed. When the next step is blocked on a human decision, set `status: gated:` rather than a `next:` value.

## Handoff

Mid-session handoffs:

- **A settled part.** When the user settles one part, offer `/cook` in your next reply unless they already asked to build it. On request or acceptance, start Cook immediately with a packet for just that part, its check and the questions that stay open. Resume discussion afterward.
- **Try it.** A request to build and iterate or “try it and see” goes straight to `/cook --prototype` without asking again. A request for a spec about a prototype goes to Mold.
- **A written spec.** When the user asks for the next step and a shape is still undecided, recommend `/mold` for a written spec as that step. Do not make the user pick the shape first; Mold puts that fork to them.

In user-facing mode, offer a prototype only after checking evidence. One small, reversible trial must settle a consequential question more cheaply than discussion or lookup.
Respect talk-only and no-writes limits. Never offer a trial by default or run a trial, benchmark, or spike yourself.

Ask conversationally: “We can’t tell from the sketch whether the toolbar fits on a phone. Cook can render it at the narrowest supported width and stop after checking for clipped buttons. The code stays unless you discard it. Want to try that?”
Wait for a clear yes before loading Cook. Clarify an ambiguous reply. After no, keep talking without another offer unless the user reopens it.
Follow any change of intent. For a requested or accepted trial, send `/cook --prototype` the question, scope, evidence (including missing inputs) and stopping point.

Before you load any next skill, tell the user in your reply each open gap, risk, and assumption that the packet carries. Skill arguments are not a reply.

At session end, write the wheypoint first if permitted. If work remains and the user hasn't selected the next step, ask via the [handoff gate](../cheese/references/handoff-gate.md). Apply the [freshness rule](../cheese/references/ask-user-question.md): only a fork already discussed conversationally this session may reach a structured question. Lead each option with the verb; the skill command is the backing detail. Every handoff carries a compact context packet:

```yaml
handoff_context:
  source_skill: /culture
  summary: <one factual sentence>
  settled: [<each item the user settled>]
  assumptions: [<each unsourced claim or unchecked hypothesis, labelled assumption>]
  evidence: [<the document path or URL behind each sourced fact>]
  proof: [<each verification condition with its state: holds, make true, or cannot>]
  open_questions: [<only blockers, if any>]
  artifact: .cheese/notes/<slug>.md  # the session wheypoint; empty for a mid-session exit
  records: [<wiki page or fallback path per written ledger entry>]
  lead: ask | take-the-lead  # the setting in force
```

Default options (pick at most three of these plus a stop):

- **Shape this into a written spec** *(recommended when the goal is known and a shape is still undecided)* — `/mold` with the context packet, or `/mold .cheese/notes/<slug>.md` when a notes slug exists.
- **Implement it** *(recommended for a clear ask)* — `/cook` with the context packet. Preserve the user's selection; Cook checks plan clarity and readiness.
- **Research more first** *(when the conversation hit a factual gap external docs could close)* — `/briesearch`.
- **Pause / resume later** — dispatch none; the session wheypoint already captured the state, so resume any time with `/cheese --continue <slug>`.

After a non-stop selection, run the selected downstream skill immediately with the context packet. `/age` is never the next step from culture — review needs a diff to look at.

## Rules

- Write only knowledge, never code, specs, commits, or PRs.
- Ask the user the decisions that shape the work, one consequential fork at a time, rather than settling them yourself. Decide the rest and log it.
- Agree when agreement is warranted; do not manufacture counterpoints to seem balanced.
- When external evidence raises an alternative ("X uses Y or Z"), name it as a trade-off in the dialogue and a candidate option — never silently recommend "add both" or "expose a knob". Consequential design choices need explicit user adjudication, not agent inference from a citation; otherwise pick one and log the alternative.
- A reaction such as "sounds good" names no option. Ask the user to state the choice, or put one named option to them as a yes-or-no question.
- When the user asks for a simpler explanation, restate the open options in plainer words. Do not present one of them as chosen.
- Label a claim with no source as an assumption in every reply and in the handoff, until a source or the user confirms it.
- Apply the shared voice kernel (lives at `../age/references/voice.md`): lead with the answer, flag confidence as `certain | speculating | don't know`, steelman, track contradictions across turns.
