---
name: culture
description: Models problems and trade-offs without writing code or specifications. Use when a workflow needs silent reasoning, or the user asks for "/culture", "no writes", "rubber-duck this", or "these bugs feel connected". Not for specs (/mold), code (/cook), or bug diagnosis and fixes (/pasteurize).
license: MIT
---

# /culture

Two modes; the invocation context, not a user flag, selects the mode:

1. **Internal mode (default).** Other workflow skills — and `/cheese` itself — invoke `/culture` silently as a thinking pass: restate the question, list assumptions, name candidate options, run a quick shape check, pick the next action. Only the resulting decision, with its record ledger, reaches the user. Callers include `/cheese` step 1, the `/cheese` **tier-2 escalation** (see `skills/cheese/SKILL.md` § Escalation; its synthesis lands in the mini-spec's `## Provenance`), and other skills' pre-dispatch reasoning.
2. **User-facing mode.** The user wants to think, not build: no production code, no spec, no PR. Investigate as deeply as the question needs, hold it open across turns rather than force convergence, record what settles (`## Record ledger`), and end with a durable `/wheypoint`. Reach this mode when the user said "no writes" / "rubber-duck this" / "just talk", asked to think through a problem ("these bugs feel connected", "I want to understand before fixing"), brought a vague idea with no settled part, or `/mold` returned the session here because not enough is known.

Do not use the user-facing mode when the user wants a written spec (`/mold`), implementation (`/cook`), a bug diagnosis or fix (`/pasteurize`), review (`/age`), or external evidence gathering (`/briesearch`) — those targets get the internal-mode call instead, and the calling skill does the work.

## Conversational navigation (prototype)

Inside a user-facing session, the user steers problem levels by ordinary conversation; this navigation supplements the Flow below.
Suggest a change of altitude when evidence shows a pattern or a gap between behavior and goals; state the interpretation and stay within the agreed evidence scope.
A suggestion does not authorize a broad audit or a downstream transition.
Read [Problem altitudes](references/problem-altitudes.md) when moving between levels, testing shared causes, or drawing relationships; internal mode never loads it.
For behavioral evaluation, use [the pressure scenarios](references/problem-altitudes-evals.md).

## Invariant

`/culture` writes no production code and no spec, and does not commit changes, open PRs, or mutate project state. What it does write is knowledge. In **user-facing mode** it records ideas, decisions, and info through the `## Record ledger`, and ends every session by writing a durable handoff, delegated to `/wheypoint` (see `## Handoff slug`); that wheypoint is written at session end only, never during the dialogue. The user declares the session over — the agent never declares convergence on the user's behalf; it may ask whether the thread feels settled, and otherwise carries it forward. In **internal mode** it writes nothing at all and hands its ledger back to the caller. Work leaves a user-facing session only through `## Handoff`.

## Flow

Both modes share this reasoning loop.

1. Restate the question or tension in one sentence. If the question rests on a false premise or a loaded assumption, name it.
2. Identify assumptions, constraints, and decision criteria.
3. Explore trade-offs and likely blast radius. When the trade-off hinges on "what does this touch", run a read-only shape check on the candidate seam — semantic caller search plus dependency/blast-radius context from the selected backend — and label each option `[low | medium | high blast radius]`. Procedure mirrors `../mold/references/shape-check.md`; culture stops at the verdict and never drafts signatures. Steelman the rejected option before settling on a recommendation.
4. Gather evidence to the depth the question needs. Start with a light wiki probe — is this already decided or already known? — per the detect-and-degrade contract in [`../cheese/references/optional-plugins.md`](../cheese/references/optional-plugins.md): at most one `ground` call in internal mode, scaled up as useful in user-facing mode; when hallouminate is absent, skip, note the absence once, and cap confidence at `speculating` when design rationale is central. In internal mode keep the rest light — a quick shape check, no deep research — so the calling skill stays fast. In user-facing mode investigate as deeply as useful: dispatch the read-only `explorer` agent for code grounding and take back its digest, rather than dumping raw reads into the dialogue; when that agent is unavailable, call the selected source-code backends directly.
5. Decide the next move. In internal mode, return a single recommendation and stop. In user-facing mode you need not force convergence: render a compact summary, the `Ideas / Decisions / Info` ledger, and confidence-tagged open questions (`certain | speculating | don't know`), then either recommend a downstream skill per `## Handoff` or defer and carry the thread forward. Once the user calls the thread over, flush the ledger, then end the session by writing the wheypoint (`## Handoff slug`), whose `next:` records where the modeling landed.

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

Missing optional tools should not interrupt the conversation. In internal mode keep tool use light; it is a fast thinking pass. In user-facing mode tool use scales to the question — investigation through the `explorer` agent, or direct source-code backend calls when it is unavailable, is expected when the modeling needs grounding.

## Output

See Flow step 5.

## Handoff slug

**Every** user-facing session ends by writing a durable wheypoint, so the modeling is resumable. Invoke `/wheypoint <focus>` and let it own compaction, secret redaction, the state-mapped suggested-skills section, and the resumable slug. Culture does not maintain its own schema; the slug contract (`status` / `next` / `mode` / `artifact` and the `## Document` body) is defined in `skills/wheypoint/SKILL.md`, which is the single source of truth.

Culture-relevant `next:` values: `culture` or `hold` to resume the modeling in a later session (defer convergence), `mold` (known goal, open shape: route to spec), `cook` (clear ask, route to implementation), or `done` when the user judges the thread genuinely closed. When the next step is blocked on a human decision, set `status: gated:` rather than a `next:` value.

## Handoff

**Pipeline:** **[culture]** → mold → cook (⇄ press) → age → cure → plate

Three exits can happen mid-session (manifesto: a piece that is ready during shaping starts at once; Culture routes to Mold for a spec or to Cook's prototype mode for a prototype):

- **A settled part.** When the user calls one part settled, offer `/cook` for that part in your next reply, while the other questions stay open. Do not make it wait for the rest or for the session end. On yes, load `/cook` with a packet for that part only, its check, and the questions that stay open. The session continues after Cook.
- **Try it.** When the user wants to try it and see, route to `/cook --prototype` with the question the prototype must answer. Do not run the trial, benchmark, or spike yourself.
- **A written spec.** When the user asks for the next step and a shape is still undecided, recommend `/mold` for a written spec as that step. Do not make the user pick the shape first; Mold puts that fork to them.

Before you load any next skill, tell the user in your reply each open gap, risk, and assumption that the packet carries. Skill arguments are not a reply.

At session end, write the durable wheypoint first (invoke `/wheypoint`), then — when the conversation reveals real work — ask via the shared handoff gate in [`../cheese/references/handoff-gate.md`](../cheese/references/handoff-gate.md). Any structured confirm reaching this gate must satisfy the freshness rule in [`../cheese/references/ask-user-question.md`](../cheese/references/ask-user-question.md) — only a fork already discussed conversationally this session may reach a structured question here. Lead each option with the verb (what the user wants to *do* next); the skill command is the backing detail. Every handoff carries a compact context packet so the downstream skill can dispatch without losing the discussion:

```yaml
handoff_context:
  source_skill: /culture
  summary: <one factual sentence>
  settled: [<each item the user settled>]
  assumptions: [<each unsourced claim or unchecked hypothesis, labelled assumption>]
  evidence: [<the document path or URL behind each sourced fact>]
  open_questions: [<only blockers, if any>]
  artifact: .cheese/notes/<slug>.md  # the session wheypoint; empty for a mid-session exit
  records: [<wiki page or fallback path per written ledger entry>]
  lead: ask | take-the-lead  # the setting in force
```

Default options (pick at most three of these plus a stop):

- **Shape this into a written spec** *(recommended when the goal is known and a shape is still undecided)* — `/mold` with the context packet, or `/mold .cheese/notes/<slug>.md` when a notes slug exists.
- **Implement it directly** *(recommended when the ask is clear and unambiguous)* — `/cook` with the context packet as the accepted contract.
- **Implement and auto-review** — `/cook --auto` with the context packet: Cook's Press loop, then `/age → /cure` for up to two cure passes; opening a PR stays manual. Pre-select it when the contract is unambiguous.
- **Try it first** *(when only a running trial can settle the question)* — `/cook --prototype` with the question it must answer.
- **Research more first** *(when the conversation hit a factual gap external docs could close)* — `/briesearch`.
- **Pause / resume later** — dispatch none; the session wheypoint already captured the state, so resume any time with `/cheese --continue <slug>`.

After a non-stop selection, run the selected downstream skill immediately with the context packet. `/age` is never the next step from culture — review needs a diff to look at.

## Rules

- Writes only knowledge — the `## Record ledger` entries and the end-of-session wheypoint — never code, specs, commits, or PRs; see `## Invariant`.
- Ask the user the decisions that shape the work — one consequential fork at a time when they're exploring — rather than settling them yourself. Decide the rest and log it.
- Agree when agreement is warranted; do not manufacture counterpoints to seem balanced.
- When external evidence raises an alternative ("X uses Y or Z"), name it as a trade-off in the dialogue and a candidate option — never silently recommend "add both" or "expose a knob". Consequential design choices need explicit user adjudication, not agent inference from a citation; otherwise pick one and log the alternative.
- A reaction such as "sounds good" names no option. Ask the user to state the choice, or put one named option to them as a yes-or-no question.
- When the user asks for a simpler explanation, restate the open options in plainer words. Do not present one of them as chosen.
- Label a claim with no source as an assumption in every reply and in the handoff, until a source or the user confirms it.
- Apply the shared voice kernel (lives at `../age/references/voice.md`): lead with the answer, flag confidence as `certain | speculating | don't know`, steelman, track contradictions across turns.
