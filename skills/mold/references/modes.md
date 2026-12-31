# The five modes of mold

Mold has no fixed entry point. Inspect the input shape and pick a starting mode. Announce the mode in one line. When not enough is known to pick one, follow § Not enough known; Mold has no mode for a vague idea.

## Routing — input shape to starting mode

| Input shape | Start mode | Heuristic |
| --- | --- | --- |
| Stack trace, "X is broken/slow/flaky" | Diagnose | error markers, `file:line` refs, symptom verbs |
| File path, PR ref, existing spec in the durable spec corpus (resolver-owned; see `SKILL.md` Curdle) | Ground | concrete artifact exists; read it first |
| Half-baked design doc with signatures or schemas | Sketch | already has interfaces; refine them |
| "I want to add X" with concrete nouns | Bounds pass → Shape | run the bounds pass first (edges → goals/non-goals), then jump to options |
| "Should we do X? thinking about Y" | Bounds pass → Grill | bounds pass first, then stress-test the tentative plan |
| Vague noun, half-sentence, "thinking about", or a new fact that reopens the goal | none | § Not enough known: return the session to Culture |

**Front-loaded bounds pass.** Every other row above selects a *secondary* mode. Regardless of input shape, mold first runs the bounds pass from `SKILL.md` Flow step 1 and opens the per-round decision ledger. For a concrete ask ("I want to add X", "Should we do X") the pass is one ledger line: goals and non-goals as the agent read them, marked `[AGENT-DECIDED]`. It becomes a question only when the goal is genuinely unknown or a leverage trigger leaves a consequential choice open. Then Shape/Grill receives the scope.

**Prior decisions count.** In every mode below, carry forward the user's choices. Still check triggered risks, weigh options and Grill when required. Ask only about an unresolved consequential fork or a new conflict with the requested scope, risk or contract. A previous answer satisfies the user turn for that fork. Do not replay settled questions.

## Not enough known

Mold starts only when enough is known: the goal is stated, and the user can name the problem it solves.
When the user cannot say what the problem is or what to build, Mold does not shape, does not save a spec, and does not invent a feature to fill the gap.

1. Name what is missing in plain words, for example who reads the page, or why customers dispute invoices.
2. When a new fact changes the goal, say that the decisions built on the old goal no longer stand. Do not edit them to fit the new fact.
3. Propose to return the session to `/culture`. On yes, load `/culture` with this packet, which keeps the notes:

   ```yaml
   handoff_context:
     source_skill: /mold
     summary: <why Mold stopped, in one sentence>
     known: [<each fact and earlier note, with the notes path>]
     open_questions: [<each missing item>]
     dropped: [<each decision that no longer stands>]
     lead: ask | take-the-lead
   ```

Culture writes no spec. It routes back to Mold once the user can state the goal ([rulings record](https://github.com/paulnsorensen/easy-cheese/blob/main/.hallouminate/wiki/easy-cheese-manifesto.md#rulings), Mold entry).

## Mode definitions

### Ground — anti-hallucination

**Job:** anchor every claim to evidence from code, docs, or prior research. When the user uses overloaded terms ("account", "session", "user"), pause and ask a canonical-term question. At the curdle atomic step, write resolved terms to the session's durable glossary at `.cheese/glossary/<slug>.md`. See `curdle.md` § Durable glossary. Downstream skills (`/cook`, `/age`, `/press`) can read these terms for naming consistency.

**On Ground entry:** after the Hallouminate probe, resolve and load the project's cumulative domain model through the Mold bundle command:

```text
python3 skills/mold/scripts/mold.pyz domain-model-target \
  --probe <unavailable|no-match|match> \
  [--corpus repo:<repo>:wiki --model <present|absent|unknown>]
```

Use the domain-model probe transport in [`../../cheese/references/optional-plugins.md`](../../cheese/references/optional-plugins.md).
Do not derive these arguments from Ground's topic-search `hit` or `miss`.

Pass `unavailable` when Hallouminate is not loaded or the probe failed. Pass `no-match` when the listing completed but contained no `repo:*:wiki` corpus. Pass `match` with the exact corpus name and its model status when the listing found one. The command accepts only explicit probe results and does not import MCP machinery. Its JSON contains `backend`, string `location`, and `wiki_reachable`. Complete the read-probe cascade before any write: wiki, tracked `docs/domain-model*`, then `<project_corpus_root()>/domain-model*`. A listed wiki corpus does not win without a confirmed model. An existing file-store model wins over a wiki corpus without a confirmed model. The resolution mirrors the `adr_target()` *pattern* in `adr.md` § Resolution. It is dynamic, and the existing model always wins. If the probe is unreachable, degrade to "not loaded" and report it. Never block Ground because the probe is unreachable. `False` means no wiki probe occurred because no hook existed or the hook raised. In that case, announce "domain model not loaded from the wiki". Do not present the file-store result as the whole picture. The model is cross-session memory. The per-slug glossary is the branch-local handoff. **Challenge immediately** when a user term conflicts with an existing model entry. Ask: "the model defines X as …, you seem to mean Y — which is it?" Challenges are LIVE here. Defer model writes to the approval gate. Curdle owns the write; see `curdle.md`. Never write inline during Ground.

**Invariant:** never say "I think the code does X" without semantic source-code evidence gathered according to the [shared routing contract](../../cheese/references/code-intelligence-routing.md).

**Exit when:** every critical claim has a citation.

### Shape — option generation

**Job:** turn a grounded problem into 2+ candidate approaches with trade-offs. Always include **Do Nothing**. Present lettered options (`A/B/C/D`) for the user to select, behind a fork card (`fork-questions.md`). The user chooses consequential forks (a question at the setting in force, per [the choice scale](../../cheese/references/leverage-scale.md)); do not settle them. Settle every other choice and log it. Give a one-line rationale for each option, not a verdict. Validate Cycle every critical assumption behind an option. Score options by the information they leave behind. Prefer the option that reduces the next maintainer's required knowledge or makes that knowledge more obvious.

**Exit when:** the user picks one option (→ Sketch). When no option survives because the goal itself is in doubt, follow § Not enough known.

### Sketch — interface lockdown

**Job:** place the change in the architecture at 10,000 ft. The output is the **Placement block** that fills `## Interface sketches` (`curdle.md` § Spec template):

- `slice:` which domain slice owns the change, or `NEW SLICE` (a `new-slice` leverage trigger)
- `spine step:` where it sits on the request path (entry → workflow → domain → infra), or `none`
- `public interface:` one signature per new or changed crust export, nothing else
- `private:` what stays behind the crust, as a one-line list of responsibilities, not signatures
- `crust delta:` new exports, cross-slice imports, or contract changes, or `none`
- `arrows:` any dependency direction the change adds, checked against [`../../cheese/references/sliced-bread.md`](../../cheese/references/sliced-bread.md)

Run the shape check (`shape-check.md`) before drafting when the change touches multiple modules or introduces a new public interface; print its summary block first. No block, no sketch. Single-module, internals-only sketches note "shape check skipped: single-module change"; that skip line satisfies the "no block, no sketch" precondition, as `shape-check.md` § When to skip defines for every sanctioned skip. Do not write bodies, helper signatures, or internal pseudocode in Sketch; those belong to `/cook`. A non-empty `crust delta` is a consequential fork.

**Acceptance notation (EARS):** for every public interface line, emit acceptance criteria in EARS form: `WHEN <trigger> THE SYSTEM SHALL <response>`. If the trigger cannot be stated precisely (e.g. pure internal utilities), fall back to prose with a `[prose-fallback]` marker.

**Language default:** when a sketch introduces a component with a free language choice, default to the repository's incumbent memory-safe typed language (Python under a strict type checker, or TypeScript in `strict` mode). When the incumbent is C or C++, treat Rust as the default for new components. Choose Go only for standalone tooling where diff uniformity dominates. Treat Elm and Gleam as niche. Reviewer familiarity and model generation accuracy dominate review speed; cross-language review throughput itself is unmeasured. Record any departure as an `[AGENT-DECIDED]` item for Grill.

**Exit when:** the Placement block is complete, every acceptance criterion uses EARS form or has `[prose-fallback]`, every cross-module call uses public interfaces, not internals, and the shape-check verdict is recorded or explicitly skipped under the gate above.

### Grill — adversarial clarification

**Job:** stress-test the chosen approach and sketched interfaces. Grill runs on consequential forks and `high` blast-radius options only. Tag each grilled item with what it moves: an acceptance criterion, a public seam, or a non-goal. An item that moves none of those, or that is no question at the setting in force, is not a user fork: batch-report it as upheld with a one-line steelman, or record it `[AGENT-DECIDED]`; either way the ledger carries its vetoable alternative (`../../cheese/references/leverage-scale.md`). Such items never become a user turn. Use **one grilled item per turn** for consequential items. Two exceptions apply: the clean-steelman batch below, and independent, already-explained forks in one review-canvas submission (`review-canvas.md`). For each consequential decision, produce at most a **steelman + tension statement**. Then present a **user fork** behind a fork card (`fork-questions.md`): uphold / amend-as-proposed / user's own call. Invoke the question primitive in [`../../cheese/references/ask-user-question.md`](../../cheese/references/ask-user-question.md). Use a real user turn. Do not render an `A/B/C/D` prose block and answer it yourself. Never self-issue verdicts for items that change the design. When the steelman fails cleanly and grilling finds nothing, you MAY batch-report items as upheld. When grilling produces an amendment, ask through the same primitive before adding the amendment to the ledger. Traverse decision branches and contract corners. Pause for a Validate Cycle when an unverified assumption appears.

**Exit when:** every branch and contract corner is touched and agent confidence ≥ user confidence.

### Diagnose — symptom inputs

**Job:** entry mode for stack traces and "X is broken". Phases:
`Build a Loop → Reproduce → Hypothesize (3–5 ranked, falsifiable) → Confirm root cause`.

**Phase 0 (Build a Loop)** is the core discipline. Agree on a fast, deterministic, falsifiable feedback technique BEFORE chasing hypotheses. Techniques include a failing test, curl/CLI script, headless browser, replay, bisection harness, or differential loop. The chosen loop becomes the Reproduction block in the bug-shaped spec. Thus, `/cook` can verify the fix against the same signal.

Diagnose is **diagnostic-only** — hand off to Shape ("what's the fix?") then Curdle emits a bug-shaped spec.

## User knobs (free-form interrupts)

`ground`, `shape`, `sketch`, `grill`, `diagnose`, `explain [fork-id]`, `validate <hypothesis>`, `prototype <question>`, `curdle`, `pause`, `enough`, plus the tier knobs `quick`, `light`, and `full` (`tiers.md`). Honour these immediately.

`explain [fork-id]` re-renders the open fork, or the named fork, with more context (`fork-questions.md` § Explain more).

`prototype <question>` launches a Prototype Cycle (`prototype-cycle.md`): a
throwaway built in a hermetic sub-agent worktree to settle an ungrillable design
unknown, returning only the answer as a digest. The code is discarded; the answer
is the keeper.

## Uncertainty markers

| Marker | Meaning |
| --- | --- |
| `[?]` | Agent uncertain; needs validation |
| `[TBD]` | User uncertain; decision deferred |
| `[BLOCKED]` | External dependency unresolved |
| `[CONFLICT <id>]` | Codebase contradicts a stated assumption |
