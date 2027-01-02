# Curdle — artifact extraction

Curdle saves a validated draft and may run while Mold continues shaping its parent. Spec writing needs no user approval. A runnable Cook handoff still needs the agent coherence self-check (see `handshake.md`). For a bounded early curd, read [`early-curds.md`](early-curds.md).

## Artifact types

Resolve the spec path: run `python3 skills/mold/scripts/mold.pyz artifact-path specs <slug>` and read `path` from its JSON reply — it anchors at the per-project durable corpus (see `../../cheese/references/formatting.md` § Corpus location). Issues stay repo-local: write them as `.cheese/issues/<slug>-NNN.md`.

| Type | When | Path |
| --- | --- | --- |
| **Spec** | Any meaningful design discussion | `$SPEC` (resolver output) |
| **Spec + Issues** | Accepted follow-ups whose disposition calls for local recovery or tracker payload | spec at `$SPEC`; issues at `.cheese/issues/<slug>-001.md`, `-002.md`, … |
| **Issues only** | Pure standalone bug tickets, no design | `.cheese/issues/<slug>-001.md`, … |

A spec is the rich container. It absorbs problem framing, requirements, approach, decisions, interface sketches, risks, and gates. An issue is a separate GitHub-flavoured item. The user can paste it into a tracker.

## Slug rules

- Lowercase the working problem statement, drop stopwords, kebab-case, cap at 5 words.
- **Validate every slug before any Curdle write.** Run `python3 skills/mold/scripts/mold.pyz artifact-path specs <slug>`. The command applies `validate_slug` and returns a nonzero status for an invalid slug. Stop on a nonzero status.
- Accept a user-passed slug only after that command returns status zero. A slug can otherwise contain `..` or `/` and write outside `.cheese`.
- Reuse the validated slug for every repo-local path. Repo-local paths include `.cheese/issues/`, `.cheese/glossary/`, and `.cheese/.out-of-scope/`. Never interpolate a raw slug into a path.
- Match the spec's parent slug for issues (`<slug>-001.md`, `-002.md`).

## Collisions

| Existing | Action |
| --- | --- |
| Same slug, status `draft` | Overwrite (default) or rev (`<slug>-v2`) — ask if unsure |
| Same slug, status `approved` | Default to rev; never silently overwrite |
| Existing spec, new issues for same slug | Append issues to that slug's series |

## Spec template

Cross-cutting house style and citation form: [`formatting.md`](../../cheese/references/formatting.md). This section owns the spec shape; formatting.md owns the voice rules and the footnote primitive.

`landing.layers` records ordered groups of canonical curd ids from the approved CurdPlan, as a one-line flow list. Leave it `[]` only when `shape` is `single`; a non-single shape requires at least one layer. Two curds cannot land side by side when both write one name or one depends on the other: Cook refuses them in two `orthogonal_flat` layers, or both between the first and last layer of a `diamond_stack`.

**Fork-id tags.** Every settled consequential fork in the decision ledger must appear in Approach, Interface sketches, and Acceptance, plus Test Contracts when the draft has them. Each line that reflects a fork carries the fork id in parentheses, for example `- AC-3: WHEN ... THE SYSTEM SHALL ... (F-3)` or `public interface: parse(...) -> Result  (F-2)`. The taste test matches the fork id literally, or every 3+ letter word of the decision text; the tag is the reliable form.

**Goal-clause tags.** Every `G-n` clause from the ledger's `goal_clauses` carries its tag on at least one Acceptance line, or on exactly one disposition line: a `Non-goals` bullet, a `Deferred follow-ups` entry, or a `[TBD]` item under `Open questions`. The pre-check fails `goal-coverage:G-n` for an untagged clause and `goal-coverage-cap:<covered>/<total>` when fewer than half the clauses reach Acceptance. See `handshake.md` § Goal coverage. Run `python3 skills/mold/scripts/mold.pyz taste-test --precheck --draft <draft> --ledger <ledger>` before the reviewer dispatch; fix every reported gap first.

```markdown
---
slug: <slug>
status: draft
source: mold-handshake
created: <YYYY-MM-DD>
confidence: <low | medium | high>
leverage: []   # fired trigger ids per `../../cheese/references/routing-policy.md` § Leverage triggers; copied from the handoff packet, extended when a later mode fires one
gates_overridden: []   # list of unchecked handshake items if the user approved saving anyway
execution_holds: []   # unresolved named holds, written at save and removed when resolved; finalize and `/cook --spec` stay held (spec-hold refusal) while it is non-empty
agent_introduced_scope: []   # approved terms the user did not type, per `handshake.md` § Scope audit table
goal_coverage: {}   # G-n -> covered | non-goal | follow-up | tbd, per `handshake.md` § Goal coverage
entity_referent_bindings: []   # binding records {noun, verdict, referent, citation, note}, per `handshake.md` § Entity-referent binding
agent_resolution: []   # the shared agent-resolution block per `../../cheese/references/agent-resolution.md`
landing:
  shape: single | orthogonal_flat | stacked_linear | diamond_stack
  layers: []
  per_layer_green: required | tip-only
  review_fixes: fold | top-up

# <Title>

## Problem
<one paragraph; what's broken or missing today, who feels it>

## Goals
- G-1: <one outcome clause of the pinned goal, verbatim from the ledger>
- G-2: <...>

## Non-goals
- <bullet>  (G-n when this bullet defers a goal clause)

## Deferred follow-ups
- **<deterministic follow-up ID>** — <summary>
  - Destination: <github_issue | roadmap_goal | local_draft>
  - State: <prepared | linked | created>
  - Reference: <local draft path | URL | durable roadmap reference>

## Grounding

Add exactly one row for each probe. Use `hit`, `miss`, or `unavailable` for `Outcome`.
Use `unavailable` when a probe cannot run. Record the attempted action in `Evidence`.
Do not leave `Evidence` blank. You can skip a probe, but do not assume its result.

| Probe | Outcome | Evidence |
| --- | --- | --- |
| wiki | <hit \| miss \| unavailable> | <wiki path and one-line finding, or what was attempted> |
| explorer | <hit \| miss \| unavailable> | <explorer digest path and one-line finding, or what was attempted> |

## Approach
<chosen option summary>

## Decisions
The table holds one row per choice. `F-n` is a question the user answered. `AD-n` is a choice the agent decided; the user can veto it. A step 4 choice is always asked, so it is an `F-n` row. A table with no rows is valid. Give every cell a value. For the step, the facts, and the closed sets, see [`leverage-scale.md`](../../cheese/references/leverage-scale.md). Major decisions also get a full ADR per `adr.md`.

| Id | Step | Requirement | Alternative | Location | Later cost | Precedent | Blast radius | Confidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| F-n | <1-4> | <the ledger's EARS requirement, verbatim> | <the alternative the user rejected> | <class \| module \| cross-module \| contract \| scope \| grand-plan \| delivery-plan> | <contained \| spreading \| structural \| n/a> | <path:line, quoted user words, or none> | <low \| medium \| high> | <certain \| speculating \| don't know> |
| AD-n | <1-3> | <the `[AGENT-DECIDED]` EARS requirement the user did not veto> | <the alternative the user can still veto> | <class \| module \| cross-module \| contract \| scope \| grand-plan \| delivery-plan> | <contained \| spreading \| structural \| n/a> | <path:line, quoted user words, or none> | <low \| medium \| high> | <certain \| speculating \| don't know> |

## Acceptance

Write acceptance criteria in **EARS form** by default:
```
WHEN <trigger> THE SYSTEM SHALL <response>
```
If the trigger cannot be stated precisely (e.g. pure internal utilities with no external event), use prose with a `[prose-fallback]` marker.

- AC-1: WHEN <trigger> THE SYSTEM SHALL <response>  (<fork-id>, <G-n>)
- AC-2: WHEN <trigger> THE SYSTEM SHALL <response>  (<fork-id>, <G-n>)

## Acceptance demonstration

This section is required. Behavior work fills the table with exactly these seven rows, each non-empty.
Non-behavior work (docs, refactor, config) replaces the table with one line: `n/a: <reason>`.
`False success` names one plausible wrong result and how the check rejects it.
Keep every row independent of the implementation: name what a user or caller observes.

| Field | Value |
| --- | --- |
| User task | <what the user wants done> |
| Input | <concrete input> |
| Entrypoint | <command, API, or UI the user touches> |
| Expected result | <observable outcome> |
| Real boundaries | <real systems, files, or services crossed, not mocked> |
| False success | <plausible wrong result and how the check rejects it> |
| Evidence | <what artifact or output proves it> |

Under the table, write the `Proof:` block of [`verification-conditions.md`](../../cheese/references/verification-conditions.md).
It lists each thing that must be true for you to verify the claim and the behavior 100%.
Each `make true` condition names the AC or the curd that makes it true. Each `cannot` condition also gets a bullet in `## Risks`.
When this section is `n/a: <reason>`, the block goes at the end of `## Acceptance`, because strict validation allows no second line here.

Proof: <the claim, as a person observes it>
- check: <the command or action that shows it>
- holds: <condition> (<evidence>)
- make true: <condition> (<AC-n or curd that makes it true>)
- cannot: <condition> (unproven: <what stays unproven>; reduced claim: <what the check shows>)

## Test Contracts

This section is optional. Include it only when the spec benefits from it.
When present, every numbered Acceptance ID appears exactly once in this table.
`expected_failure` names a deterministic witness and the expected failing assertion.
`mode` is `tracer`, `contract-matrix`, or `guard`.
The seam is the outer boundary that proves the behavior.
A matrix names its ratified interface version and each unique row identity.
Separate row identities with `<br>`.
A guard or tracer leaves those cells blank.
Add one row for each criterion.

| Acceptance ID | Interface referent | Outermost stable seam | Expected failure | Mode | Interface version | Matrix rows |
| --- | --- | --- | --- | --- | --- | --- |
| AC-1 | <public interface> | <existing outer seam> | <witness and expected failing assertion> | tracer | | |
| AC-2 | <public interface> | <existing outer seam> | <witness and expected failing assertion> | contract-matrix | <ratified version> | <row 1><br><row 2> |

## Interface sketches

The Placement block from Sketch (`modes.md` § Sketch). Architecture at 10,000 ft, not bodies.

```text
slice:            <owning slice | NEW SLICE>
spine step:       <entry | workflow | domain | infra | none>
public interface: <one signature per new or changed crust export>  (<fork-id>)
private:          <responsibilities that stay behind the crust>
crust delta:      <new exports | cross-slice imports | contract changes | none>
arrows:           <dependency directions added, or none>
```

## Risks
- <bullet>

## Open questions
- [TBD] <question>
- [BLOCKED] <question> — <unblocker>

## Quality gates
- <runnable command>: <expected result>

## Curds
<the host-validated typed CurdPlan when present; list each linked early mini-spec with slug, resolved path, covered G-n clauses, dependencies, and state. Keep unresolved parent work here.>

## Reproduction (Diagnose only)
<failing test, curl, replay command, etc.>

## References
<one footnote definition per cited source; include only when out-of-scope evidence was cited above per `../../cheese/references/formatting.md` § Citations>
```

`source: mold-handshake` marks the strict full-spec path. `source: mold-curd-mini-spec` marks a strict early curd with a required `## Parent` section.

Curdle writes only the template above and gates it with `validate-spec --strict`, which enforces the hardened format *and* the `source:` marker unconditionally.

### Current mold-spec schema (generated)

The `mold-spec` document contract enforced by `validate-spec` (`shape-check.md`), refreshed by `scripts/render_generated_regions.py` from the `MoldSpecDocument` model in `src/easy_cheese_schemas/contracts.py`. Do not hand-edit the generated region.

<!-- BEGIN GENERATED: mold-spec-schema -->
document mold-spec {
  section "Problem"
  section "Goals"
  section "Non-goals"
  section "Deferred follow-ups"?
  section "Grounding" {
    columns: ['Probe', 'Outcome', 'Evidence']
    per_row: ['Probe and Outcome are drawn from their closed sets', 'Evidence is non-empty, including for unavailable outcomes']
  }
  section "Approach"
  section "Decisions"
  section "Acceptance"
  section "Acceptance demonstration"? {
    columns: ['Field', 'Value']
    per_row: ['the seven declared Field names each appear exactly once', 'every Value cell is non-empty', "non-behavior work uses one 'n/a: <reason>' line instead"]
  }
  section "Test Contracts"? {
    columns: ['Acceptance ID', 'Interface referent', 'Outermost stable seam', 'Expected failure', 'Mode', 'Interface version', 'Matrix rows']
    per_row: ['tracer rows leave Interface version and Matrix rows blank', 'contract-matrix rows require both Interface version and Matrix rows']
  }
  section "Interface sketches"
  section "Risks"
  section "Open questions"
  section "Quality gates"
  section "Curds"
  section "Reproduction"?
  section "References"?
}

rule acceptance-demonstration-complete: "Strict validation requires seven non-empty demonstration fields or an n/a line."
rule ac-coverage-exactly-once: "Every Acceptance ID must appear exactly once in the Test Contracts table."
rule tracer-row-blank-matrix-cells: "Tracer rows must leave Interface version and Matrix rows blank."
rule contract-matrix-row-requires-both: "Contract-matrix rows require both Interface version and Matrix rows."
rule grounding-probe-recorded: "The Grounding table must record the wiki probe exactly once with non-empty evidence."
rule delegation-digest-recorded: "The Grounding table must record the explorer probe exactly once with non-empty evidence."
rule landing-closed-class: "landing fields take only their declared values; layers is empty when shape is single."

type AcceptanceDemonstration {
  fields? Mapping[str, str] = {}
  na_reason? str = ''
}

type GroundingRow {
  probe GroundingProbe
  outcome GroundingOutcome
  evidence str
}

type Landing {
  shape LandingShape
  layers? tuple[tuple[str, ...], ...] = ()
  per_layer_green? PerLayerGreen = required
  review_fixes? ReviewFixes = fold
}

type MoldSpecDocument {
  frontmatter MoldSpecFrontmatter
  acceptance_ids? tuple[str, ...] = ()
  test_contract_rows? tuple[TestContractRow, ...] = ()
  grounding_rows? tuple[GroundingRow, ...] = ()
  acceptance_demonstration? AcceptanceDemonstration | None = None
}

type MoldSpecFrontmatter {
  slug str
  status str
  source str
  created str
  confidence SpecConfidence
  gates_overridden? tuple[str, ...] = ()
  agent_introduced_scope? tuple[str, ...] = ()
  entity_referent_bindings? tuple[Mapping[str, object], ...] = ()
  execution_holds? tuple[str, ...] = ()
  landing? Landing | None = None
}

type TestContractRow {
  acceptance_id str
  interface_referent str
  outermost_stable_seam str
  expected_failure str
  mode TestContractMode
  interface_version? str = ''
  matrix_rows? tuple[str, ...] = ()
}

enum GroundingOutcome = "hit" | "miss" | "unavailable"

enum GroundingProbe = "wiki" | "explorer"

enum LandingShape = "single" | "orthogonal_flat" | "stacked_linear" | "diamond_stack"

enum PerLayerGreen = "required" | "tip-only"

enum ReviewFixes = "fold" | "top-up"

enum SpecConfidence = "low" | "medium" | "high"

enum TestContractMode = "tracer" | "contract-matrix" | "guard"
<!-- END GENERATED -->

## Issue template

```markdown
---
slug: <slug>-<NNN>
status: open
flavor: bug | chore | slice
parent_spec: <slug>
---

# <One-line summary>

## Context
<why this exists, in 1–3 sentences>

## Acceptance
- AC-1: <bullet — verifiable outcome>

## Notes
- <optional caveat or pointer>
```

## Two-phase Curdle for accepted follow-ups

Accepted follow-ups use a local-first two-phase Curdle. Each receives a deterministic follow-up ID composed from the spec slug and its one-based ordinal, for example `mold-follow-up-routing-F001`.

### Phase one — local write-ahead state

Preserve every existing Curdle by-product: the spec, ADRs, glossary, domain model, and all rejected-direction records. Add a local issue draft for each accepted follow-up that needs a recoverable tracker payload. Before any external call, persist its ID, destination, `prepared` state, and draft reference in `Deferred follow-ups`.

`$SPEC` is the authoritative store for prepared follow-up state because the resolver anchors it in the durable project corpus. Local issue drafts are auxiliary publication payloads, not the authoritative record. Stage and move this complete local set under the existing atomic-write rule before phase two begins.

### Phase two — external publication and reconciliation

Only units whose approved action is **create/link now** and whose destination is external enter phase two. A local issue draft destination completes as `prepared` in phase one:

- For GitHub Issues, use the host GitHub capability first and `gh` as the portable fallback. Discover repository labels and issue forms instead of assuming them.
- For roadmap goals, run the owned `/wiki-roadmap` workflow when that skill and its required capability are available. New roadmap creation and extension remain owned by that workflow.
- Put the deterministic follow-up ID in every published item. On every retry, search for the exact deterministic follow-up ID before creation. If an exact match exists, link it. You SHALL NOT create a duplicate.
- A reused external item becomes `linked`; a newly published item becomes `created`. Reconcile that state and the final URL or durable roadmap reference into `Deferred follow-ups`.
- When a capability is unavailable or publication fails, retain the recovery draft. Keep the follow-up prepared. Report the failed action and retry path. Continue without blocking the approved spec.

Finish roadmap publication and all mechanical spec reconciliation before the implementation handoff. Reconciliation records the already-approved result; it does not reopen the design.

## ADRs (durable by-product)

Write the session's non-obvious decisions as durable ADRs after the coherence self-check passes. Include them with the durable spec in phase one's local atomic write. Both stay in the durable project corpus. The spec is the approved implementation contract. The ADRs preserve its rationale. Resolve the corpus **dynamically**. Probe for the consumer's `repo:<their-repo>:wiki` hallouminate corpus. Write there when it exists. Otherwise write a tracked `docs/adr/<slug>-NNN.md`. Never hardcode a corpus name. See [`adr.md`](adr.md) for the full resolution rule and the ADR format.

## Durable glossary (by-product)

Write resolved canonical terms to `.cheese/glossary/<slug>.md` in the same atomic step as the spec and ADRs. Downstream skills (`/cook`, `/age`, `/press`) read this file for naming consistency. The glossary is the output of the Ground phase's term resolution; it is not reconstructed from the spec.

Format:
```markdown
# Glossary — <slug>

| Term | Canonical meaning | Code referent (file:line or NEW ENTITY) | Avoid |
| --- | --- | --- | --- |
| <term> | <one-line definition> | <referent> | <losing synonym, …> |
```

The `Avoid` column records losing synonyms that the Ground phase rejected in favour of the canonical term. Separate multiple synonyms with commas. Use `—` when none exist. Omit the file if Ground resolved no terms and no overloaded-term dialogue occurred.

## Domain model (cumulative by-product)

During the same atomic step as the spec, ADRs, and per-slug glossary, merge the session's resolved terms with their **Avoid synonyms**. Merge them into the project-level domain model. After the Hallouminate probe, resolve the target through the Mold bundle command:

```text
python3 skills/mold/scripts/mold.pyz domain-model-target \
  --probe <unavailable|no-match|match> \
  [--corpus repo:<repo>:wiki --model <present|absent|unknown>]
```

Pass `unavailable` when Hallouminate is not loaded or the probe failed. Pass `no-match` when the listing completed but contained no `repo:*:wiki` corpus. Pass `match` with the exact corpus name and its model status when the listing found one. The command accepts only these explicit probe results; it does not import or invoke MCP machinery. It emits canonical JSON with `backend`, string `location`, and `wiki_reachable`. Preserve the resolver's wiki, tracked `docs/`, then XDG read precedence and report a `wiki_reachable: false` fallback before writing a file target.

The per-slug glossary is a branch-local handoff. The domain model is cumulative cross-session memory. It builds the project's ubiquitous language across every session. Add only context-specific terms. Never add general programming concepts.

Merge, don't overwrite:
- **New term** — append an entry.
- **Changed term** (definition, referent, or Avoid set differs) — update that entry in place.

Entry format:
```markdown
**<Term>** — <definition>.
_Avoid_: <syn1>, <syn2>
_Code_: <file:line (or NEW ENTITY)>
```
Omit the `_Avoid_` line when no synonyms were rejected.

**Lazy context-map split.** A single bounded context lives as one `domain-model.md` at the store root. When a **second** bounded context crystallises, split lazily into:
- `domain-model/index.md` — the context map: the bounded contexts and their relationships (Pocock CONTEXT-MAP shape).
- `domain-model/<context>.md` — one page per bounded context, each holding that context's entries.

Do not pre-split for a single context. This layout is identical across all three stores selected by the bundle command (wiki, `docs/`, XDG corpus).

## Rejected-directions store (by-product)

Write the rejection to `.cheese/.out-of-scope/<slug>-NNN.md` when the agent-introduced-scope audit **rejects a direction**. Do the same when the handshake rejects it. Rejections include "drop <term>" for an approach or design knob, and "not that approach." An explicit deferral becomes a follow-up candidate. A rejected direction is not a follow-up candidate.

Format:
```markdown
# Rejected direction — <slug>-<NNN>

## Direction
<one-line description of what was rejected>

## Rationale
<why it was rejected, in 1–2 sentences>

## Context
Session: <slug>; rejected at: <handshake | scope-audit>
```

`/cheese` consults this store before it proposes a direction again. Do not write ordinary scope boundaries or accepted follow-ups here. Non-goal-only dispositions create no artifact. Accepted follow-ups use `Deferred follow-ups` and any auxiliary `.cheese/issues/` recovery draft. Write only direction-level rejections. These include approaches, design knobs, and named features that the user explicitly declined. Note: this store uses the dot-prefixed path `.out-of-scope`. Its sibling stores, `glossary/`, `issues/`, and `specs/`, do not use dot prefixes. Each scan must explicitly target the dotted path. A bare `.cheese/*` glob does not match it.

## Spec-verify pass (optional)

Run `/spec-verify` as an independent spec-review pass before the hand-off when the harness provides it. Skip it without a warning when it is absent. Note the absence once. This pass is optional. It must not block Curdle in an environment that does not bundle the skill. Never create a hard dependency on it.

Detect the skill at the instruction level, not in code. Check whether `/spec-verify` appears in the agent's available toolset. Use the pattern in `../../cheese/references/optional-plugins.md` § Probe pattern. Do not use `command -v` or another shell probe. `/spec-verify` is a skill, not a `$PATH` executable.

## Atomic write

Stage to a temp directory under `${TMPDIR}` first, then move into place. Never leave partial files on a write failure.

### Write → read-back → completion record

This is the runtime home of the **Durable writes** coherence gate (`handshake.md` § Agent key). The gate locks the commitment before the handshake; this step honours it. For each durable write — every ADR and the domain-model merge — run:

1. **Resolve** the target dynamically. For the ADR, use the resolution procedure in [`adr.md`](adr.md) § Resolution. For the model, run the `domain-model-target` bundle command shown above with the Hallouminate probe result. It emits `backend`, string `location`, and `wiki_reachable`; `False` means that the wiki probe was not consulted because it was unavailable. Thus, its `file` backend is a degraded fallback, not a confirmed absence. This condition triggers the loud fallback below.
2. **Write** to that target: `add_markdown` when the backend is `hallouminate`, a staged file write when it is `file`.
3. **Read back** the entry and confirm that it exists. For the wiki backend, use `ground` or `read_markdown`. For the file backend, read the file again. Treat a write that you cannot read back as a failure. Fail loudly, and do not claim the write.
4. **Record** it in the curdle completion record printed to the user: one line per durable write naming `<artifact> → <location> (<backend>)`.

**Loud fallback.** If hallouminate is unavailable and the resolver degrades to a file backend, state this in one visible line. File backends include `docs/adr/…`, `docs/domain-model*`, and the XDG corpus. Never write silently to files when the author expected the wiki. See the absent-plugin degrade contract in [`../../cheese/references/optional-plugins.md`](../../cheese/references/optional-plugins.md).

## Typed planner dispatch

Before this procedure, run the digest-bound fresh-context fork taste test on the dialogue-state draft. It must pass for a runnable handoff; failures reopen only named forks, with two correction rounds. A blocked draft may still be saved with named holds. Prepare the typed plan before the user chooses Cook so the displayed coverage is exact.

1. **Dispatch** a fresh-context planner with the brief from `python3 skills/mold/scripts/mold.pyz planner-brief request.json`. Build the `PlannerRequest` from the current draft spec text, and give the planner that text with the brief's schema, exact objective, rules, and examples. Do not write a replacement schema. The examples show the `AgentWriterView` `kind`/`payload` envelope; replace their sample scope and key with the real work. Keep rationale outside forbidden `reason` and `unresolved_work` fields. Complete, partial, and blocked outcomes have distinct rules in the brief. Do not repair the returned objective, discard uncertainty, merge curds, or omit required work.
2. **Validate and normalize** the planner's writer envelope with `python3 skills/mold/scripts/mold.pyz normalize-planner writer.json --request request.json --invocation invocation.json --base <checkout> --output planner-result.json`. `<checkout>` is the Git checkout that holds the base code. Run commands directly by default. For filtered output, use `set -o pipefail` before a pipeline and stop on a nonzero status before later commands. The host rejects malformed or wrong-kind output before display. The host derives the dependencies and the exclusions from the `writes`, `provides`, and `needs` of each curd, so curds can share a file.
3. **Still invalid after one retry** — save the draft with a plan hold. Do not publish or dispatch an invalid plan.
4. **On success**, run `python3 skills/mold/scripts/mold.pyz plan-view planner-result.json --base <checkout>` and print its output before any Cook choice. It gives the reason for each dependency and exclusion, the files that the host did not check, and the callers that no curd writes. When `code-review-graph` cannot give the callers, the view says so once. The view never changes the plan. The user's Cook selection covers this exact plan. When candidate curds are two or more, settle the landing shape before execution.
5. Persist the draft spec and host-validated `PlannerResult` and `CurdPlan`. Do not mutate a displayed execution plan; a change requires a new user Cook selection.

### Trace one required input (optional prototype)

When the request or an acceptance check says one change must use another's **new output**, take both exact write names from that requirement, not from the planner reply. For example, navigation must use the flattened sidebar. Before the Cook choice, compare the normalized plan with that requirement:

```bash
python3 skills/mold/scripts/mold.pyz plan-view planner-result.json --base . \
  --consumer-write src/left-nav-toc.txt --requires-write src/flat-sidebar.txt
```

This invocation prints JSON instead of the normal view. On success, read `status`: `same-curd` puts both changes together, and `dependency` records the named input across curds. `missing-dependency` lists the missing declarations. `ambiguous-write` or `unclaimed-write` means the exact names do not identify one writer each. Show discrepancies alongside the normal view. Do not infer a dependency from an exclusion or silently repair the plan.

The trace checks one prediction, not the whole split. It neither selects nor starts Cook. Compare it with Cook's first dispatch only for the same request ID, plan ID and plan digest.

## Finalization

Finalize the selected spec and plan before bound curd execution. The host owns three values and sets each once:

- `REQUEST_ID` is the `request_id` of the `PlannerRequest`. Keep it stable on an identical retry.
- `ARTIFACT_ROOT` is `.cheese/cook/<slug>-artifacts`. Mold and Cook use the same directory.
- The operation id is `<slug>-<ordinal>`. Keep it for an identical retry. Increase the ordinal when an input changes.

After the user selects Cook for the displayed scope or plan, finalize bound curd work. Finalization takes no user approval record or taste-result argument:

```bash
python3 skills/mold/scripts/mold.pyz finalize "$SPEC" \
  --artifact-root "$ARTIFACT_ROOT" \
  --operation-id "<slug>-<ordinal>" \
  --request-id "$REQUEST_ID" \
  --planner-result "$PLANNER_RESULT_JSON" \
  --plan "$CURD_PLAN_JSON"
```

`--plan` may be omitted when `PlannerResult` embeds the exact plan. Pass `--save-approved` only to save with unchecked coherence items. It adds a hold, so the result remains `saved-not-ready`; it does not authorize Cook. A fresh user decision and updated spec are required before re-finalization.

Read `status` in the output, not only the exit status. A nonzero exit status is an input error; stop. `ready` stores `request_id`, `spec_ref`, `planner_result_ref`, `plan_ref`, and `coverage` at `result_path`. `saved-not-ready` exits zero and lists unmet `requirements` and holds, but gives no executable refs. A spec saved before the choices table fails finalize with `choices-table-missing` until Mold rewrites `## Decisions` as the table and saves it again.

For `ready`, render the ready branch of [`handoff-menus.md`](handoff-menus.md). The printed `command` is `/cook --auto --result <result_path>`; run it only when the user selects an automatic choice. A manual choice uses `/cook --safe --result "$RESULT_PATH"`. Cook reads the ready refs from `result_path` and passes them to the host's `execute_bound_plan`. For `saved-not-ready`, show each hold and requirement. Do not dispatch bound execution.

## Hand-off

Do not render this hand-off until phase-two publication attempts and the mechanical `Deferred follow-ups` reconciliation are complete.
After writing, first print the choices again, in the order set by [`handoff-menus.md`](handoff-menus.md): each shown choice (`AD-` rows at step 2, plus step-3 rows shown while the setting was take the lead) with its id, requirement, and alternative, then one line with the count of recorded (step-1) choices and the spec path. Then suggest the next step inline. **Never auto-invoke.**

| Artifact | Suggested next step |
| --- | --- |
| Spec | `/cook --auto --spec "$SPEC"` (standalone) or the printed `/cook --auto --result <result_path>` (bound) after explicit selection; add `--hard` when the user passed it |
| Issues | Paste each into your tracker, or `gh issue create --body-file <path>` |
