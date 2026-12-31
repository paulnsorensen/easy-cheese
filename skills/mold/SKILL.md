---
name: mold
description: Turn a known goal into a validated spec. Use when a leverage trigger fires or the user requests a spec or design. Trigger on "let's design X", "shape this into a spec", "what should the API for Z look like", or "/mold". A feature ask with zero fired triggers is a `/cook` mini-spec, not by itself a request for design.
license: MIT
metadata: {dispatches-agents: true}
---

# /mold

For new requests outside design or specification (e.g. fixing a failure or just talking) or with unclear ownership, follow [entry routing](../cheese/references/classification.md) once.
Keep Cook preparation and diagnosis for a spec in this Flow.
Before new Mold work from any entry, run the [rejected-directions check](../cheese/SKILL.md#rejected-directions-check) once for this scope. Reuse a prior check and answer; do not reroute.

Use `references/tiers.md`: **Quick** writes a mini-spec, **Light** covers open forks, **Full** runs the whole Flow. Check **Execution gate** before Bounds. For an already selected plan, record routine output from this Flow and its references in artifacts instead of printing it. Surface blockers and decisions that still need the user.

## Flow

1. **Bounds pass** — If the goal is unknown or a new fact reopens it, stop: name what is missing and offer `/culture` with the notes kept (`references/modes.md` § Not enough known). Otherwise open the `Goal / Lead / Decided / Asking / [AGENT-DECIDED]` ledger with the goal pinned as one sentence; only an explicit user fork changes it. Split it into 2–6 `G-n` outcome clauses, one observable outcome each. Print the `Proof:` block: each thing that must be true for you to verify the claim and behavior 100%. No block, no fork or spec ([conditions](../cheese/references/verification-conditions.md)). Map every input's goals and **non-goals** as one `[AGENT-DECIDED]` line; ask the user only when the goal is genuinely unknown or a leverage trigger fires and leaves a consequential choice open. Reuse settled answers. Run the shape check, then run `python3 skills/mold/scripts/mold.pyz tier` with the verdict, each fired leverage trigger, and the fork and curd counts; announce its `line`, then any `references/tiers.md` upgrade. For built or in-flight spec edits, follow `references/spec-change.md` at any tier. Otherwise Quick exits here to `## Agent-invoked mini-spec mode` without a write-approval turn. Upgrade on new evidence; never downgrade silently.
2. **Route** — Choose the secondary mode from `references/modes.md`, announce it, and correct false premises first.
3. **Dialogue** — consequential forks are the user's to pick. A fork is consequential when it is a question at the setting in force (`../cheese/references/leverage-scale.md`). Every other fork is `[AGENT-DECIDED]`. Supply options, trade-offs, and evidence before you ask. Ground each critical claim through code, the [Validate Cycle](references/validate-cycle.md), or a [Prototype Cycle](references/prototype-cycle.md), each announced first. Resolve every contradiction. Render the decision map after three consecutive fork questions, or on request.
4. **Sketch** — For work across modules or with a new public interface, run `references/shape-check.md`. Bind identity and role nouns to code referents. Record the Placement block; no bodies.
5. **Plan and validate** — run the fresh-context fork-coherence taste test with `python3 skills/mold/scripts/mold.pyz taste-test`; a failure reopens only named forks, and the third failed verdict stops. The taste review guides the spec but is not a Cook execution reference. For Full or bound curd work without a matching validated plan, dispatch a typed `PlannerRequest`, validate its `PlannerResultWriterView` (one retry, then save without runnable inputs), and normalize on the host. A clear single-curd task at Light uses standalone Cook without a planner. See `references/curdle.md` § "Typed planner dispatch".
6. **Readiness check** — Before saving, run the coherence self-check and strict spec validation. Save a draft when unresolved parent work remains; record each hold in `execution_holds:`. Finalization refuses ready while an entry remains. User approval is not a prerequisite for writing. Before Cook, require an explicit user selection per **Execution gate**. See `references/handshake.md` and `references/early-curds.md`.
7. **Curdle** — Resolve the durable spec path with `python3 skills/mold/scripts/mold.pyz artifact-path specs <slug>` and read `path` from its JSON reply. Write the validated draft and read it back. Retain typed plan evidence and unresolved holds. Write local issue drafts and durable decisions; publish follow-ups only after their own approval. A concrete bounded curd may use `references/early-curds.md` while Mold continues shaping its parent. The selected spec path can enter standalone Cook; bound curd execution also receives validated direct refs, never a pointer.
8. **Offer Cook or keep shaping** — after reconciliation, follow **Handoff**. If the user selects bound curd execution, run `scripts/mold.pyz finalize` and pass only ready direct inputs. Without a selection, keep shaping or stop.

Portability: [rules](../cheese/references/harness-portability.md). Slash commands are host renderings, not the control model.

## Follow-up candidates

Every non-goal and explicit dialogue deferral becomes a `[FOLLOW-UP?]` follow-up candidate. Dispose of the set before a runnable Cook handoff; details: `references/handshake.md` § Follow-up disposition.

## Modes

| Mode | Use when | Goal |
| --- | --- | --- |
| Ground | A file, bug, or existing doc is named | Verify facts against evidence |
| Shape | The goal is known but approach is open | Compare viable options (Do Nothing always included) |
| Sketch | Interfaces or module boundaries matter | Lock responsibilities and seams |
| Grill | A favoured approach needs stress-testing | Steelman each item, then put every design-changing call to the user as a fork |
| Diagnose | A spec needs the cause of a failure | Build a Loop → reproduce → hypothesize → confirm root cause |

Modes: references/modes.md. Evals: references/evals.md. Canvas: [review-canvas.md](references/review-canvas.md).

## Agent-invoked mini-spec mode

The Quick tier and `/cheese` tier 1 use [mini-spec mode](references/mini-spec-mode.md) without a write-approval turn. If called by `/cheese`, return the validated path and choices without asking or dispatching. Otherwise, unless already selected, show one plan and ask one direct Cook question. On selection, resume Cook or dispatch `/cook --auto --spec <path>` for clear standalone work. Honor `--safe` per **Handoff**. Append `--hard` when the user passed it.

## Preferred tools and fallbacks

Call source-code search, read, and edit backends according to [`code-intelligence-routing.md`](../cheese/references/code-intelligence-routing.md). Shape checks use semantic caller search plus dependency context; procedure: `references/shape-check.md`.

Mold-specific tools beyond source-code routing:

| Need | Prefer | Fallback |
| --- | --- | --- |
| External validation | `/briesearch` with Context7/Tavily | user docs, repo docs, or note as unverified |
| Wiki grounding (Ground entry + decision points; scope per `references/grounding.md` § When to probe) | `mcp__hallouminate__list_corpora` + `mcp__hallouminate__ground` on `repo:<repo>:wiki` | record `hallouminate: absent` in the ledger, proceed on code evidence, and cap at `speculating` when design rationale is central |

**The grounding record precedes the first structured question:** the ledger holds a probe result — citations or `hallouminate: absent` — first. Mark each unsupported claim `[?]` until settled.

## Sub-agent context gate

`/mold` owns the dialogue, contradictions, and approval state. Do not delegate these items. Delegate evidence-heavy code work to a fresh-context `explorer` and external research to a `researcher`. **Shape uses an explorer digest as input.** Record parent-context exploration as a degraded path. See `references/context-budget.md` for budgets and checkpoints.

### Spec provenance and Test Contracts

Every Mold-produced spec carries a provenance marker in frontmatter:

```yaml
source: mold-handshake | agent-mini-spec | mold-curd-mini-spec
```

A spec has no `disposition` field. `## Test Contracts` is optional, and no gate requires it; see `references/curdle.md` § Test Contracts.

### Fork taste gate

`python3 skills/mold/scripts/mold.pyz taste-test` binds the verdict to draft SHA256 and each settled fork. Reject stale, partial or blocked verdicts. Pass approved metadata unchanged per **Handoff**.

Each fork appears in Approach, Interface sketches, and Acceptance, plus Test Contracts when the draft has them. Do not rename sections. Tag reflecting lines with fork id and run `taste-test --precheck` before dispatch. `goal` must survive verbatim in Problem statement (`goal-drift`); each `G-n` clause carries an Acceptance or disposition tag (`goal-coverage`). See `references/curdle.md` § Spec template and `references/gate-graph.md`.

## Execution gate

Mold may save a validated parent spec or early curd mini-spec without an approval turn. Never start Cook from a saved spec, silence, “looks good” or `--auto` alone. The user must select the exact curd or parent scope. Neither Stabilize nor an answer about design or inputs selects Cook.

- **Clear plan on entry.** A build request selects the scope and approach settled in conversation or a validated handoff. For one remaining consequential choice, ask only that question and resume without another vote. Apply any clear amendment. Keep decisions and exclusions. Reuse only matching inputs. Save the spec or mini-spec and execution steps (Light: `## Approach`; bound: typed plan). Run `validate-spec --strict` on the saved spec and check the steps against it. Stop on missing or failed checks. Pass the path and results to Cook. No recap or Cook menu.
- **No clear plan on entry.** For a build request, distill intent into the right spec, plan the curds, show one recommended plan and wait once.

Derive checks from evidence. Decide routine splits, order and PR grouping unless reserved. Reuse answers, including on leverage. Ask only about unresolved consequential choices or changed scope, risk or contract outside the request. Resume as authorized. Early curds require a clear destination. Respect holds, hard stops, `--safe` and explicit limits.
Print the narrowing delta (`taste-test --coverage`) and scope audit table before presenting any Cook option (`references/handshake.md`). A failed bound finalization leaves a saved draft without executable refs.

## --hard

Mold never runs the metacognitive check. Plate alone runs it at the
verified-artifacts boundary. Mold appends `--hard` to every Cook command that
it emits when the user passed the flag.
See `../hard-cheese/references/composition.md`.

## Handoff

**Pipeline:** culture → **[mold]** → cook (⇄ press) → age → cure → plate

Run [`python3 skills/mold/scripts/mold.pyz curd-count`](references/curd-count.md) for sizing. A draft offers no Cook command by itself. For an offer follow `references/handoff-menus.md` and the [handoff gate](../cheese/references/handoff-gate.md); never pre-select.

On explicit Cook selection, resume the calling Cook or start it this turn, never both. Standalone: `/cook --auto --spec <path>`. For bound work run [`mold.pyz finalize`](references/curdle.md#finalization). Bound curd work dispatches the printed finalize command field (`command`) only for `ready`: `/cook --auto --result <result-path>`. Default: review and fixes through Plate to open a PR, not merge. Replace `--auto` with `--safe` on request. Append `--hard` when the user passed it.

## Rules

- Dialogue first; artifacts are the by-product.
- **Tiered lettered options.** Consequential forks use `A/B/C/D` choices via the question transport at `../cheese/references/ask-user-question.md`. Never decide them silently. Every other choice is `[AGENT-DECIDED]` by default: make the call, log a one-line vetoable alternative in the ledger, and do not ask. A fork is valid only after its depth was contributed in-dialogue first. Precede every structured question with visible prose that weighs the fork and the evidence. Keep one open picker in conversation. In the optional review canvas, independent, already-explained fork cards may share one batch; dependent forks wait for agent reconciliation.
- **Fork cards.** Before each consequential question, show a fork card: its basis ("Based on X and Y, the next question is ...", citing ledger ids), what it decides, what it moves, and each branch as a symbol table or plain-text graph. Offer `Explain more` as a choice; an unclear reply re-renders the same fork with more context ([fork-questions](references/fork-questions.md)).
- **Altitude tag.** Every `Asking` fork names the acceptance criterion, public seam, or non-goal it moves. A fork that moves none, or that is no question at the setting in force, is `[AGENT-DECIDED]` or a follow-up candidate, never a user question.
- **Decision ledger.** Each round prints `Goal / Lead / Decided / Asking / [AGENT-DECIDED]`, the goal verbatim. `Decided` and `[AGENT-DECIDED]` entries are EARS requirements ([ledger](references/decision-ledger.md)). Curdle persists consequential decisions to [ADRs](references/adr.md) and minor ones to the spec. The taste verdict names every settled consequential entry exactly once.
- **Decision map and fork-round cap.** Stop after three consecutive fork rounds that add no new evidence, or three consecutive forks that fail the altitude tag, or when the user requests a decision map. Show completed forks, remaining forks, and a ready or blocked verdict. A fourth round requires new grounding, a delegated digest, or a `/wheypoint` checkpoint. The map creates no artifact.
- Do not implement code or write production files in Mold.
- Do not silently settle uncertain claims or open questions.
- Apply the shared voice kernel at `../age/references/voice.md`. Correct false premises. Mark each critical claim's confidence as `certain | speculating | don't know`. Steelman before you dismiss. Depth informs a question, never replaces it.

The generated [`../cheese/references/schema-intertwine.md`](../cheese/references/schema-intertwine.md) lists every published schema and its contract model.

## Agent resolution

Resolve delegates through [`../cheese/references/agent-resolution.md`](../cheese/references/agent-resolution.md).

| Work | Preferred types | Permissions/isolation | Minimum power | Effort | Fallback |
| --- | --- | --- | --- | --- | --- |
| Explore the codebase | explorer | read-only, fresh-context | default | medium | compatible explorer, then general |
| Research external constraints | researcher | read-only, fresh-context | default | medium | compatible researcher, then general |
| Plan for approval | planner, general | read-only, fresh-context | powerful | high | compatible planner, then general |

The canonical mold spec or mini-spec carries the shared `agent_resolution` block.
Commands: [`references/commands.md`](references/commands.md).
