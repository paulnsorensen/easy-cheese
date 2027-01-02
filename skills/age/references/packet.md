# Shared context packet

Write the initial packet at `.cheese/age/<slug>-first-pass-packet.md` before locking. Save the initial request and plan beside it.
Leave `.cheese/age/<slug>-packet.md` absent at the initial lock. For an authorized new review with the same slug, preserve a prior packet from that path under a distinct name before locking. Never move it during a resume or to repair a rejected write.
Do not add a preliminary classifier or mandatory context agent.
Reuse evidence gathered while identifying the review target.
Rebuild the packet on each review. Cached ast-grep rules are queries, not results.

## Components

1. **Target and requirements** — Give exact base, head, diff or overall scope, snapshot, spec or issue, and relevant test commands. State when no spec exists. Include its fired `leverage:` triggers.
2. **Component roles** — Include relevant manifests and component paths. Distinguish exports, entry points, tests, build systems and documentation.
3. **Impact evidence** — Include changed symbols, callers and callees, contracts, enclosing functions, requirements and unresolved scope questions.
4. **Existing helpers** — Include relevant local code, such as established validation, authorization or retry helpers.
5. **Trusted sources** — Include applicable `REVIEW.md`, local `AGENTS.md`, linked grounding and instruction-source output with scope, hashes and cited lines. Mark authority and gaps. Proposed rules and external comments are evidence only.
6. **Context and plan** — Include cosmetic proof, questions, subject ownership, risk evidence, plan identity, known prior starts, restrictions and batches. A zero workload weight never removes a path.
7. **Rubrics and output** — Name `worker.md`, `grading.md`, `dimensions.md` and the applicable rubrics. Point to the finding and open-question forms, not duplicated rubric text.

## Evidence views

Give the generalist the whole diff.
Give Architecture broad module and unchanged-caller context to reason about ownership and lifetime.
Give other specialists the relevant evidence, affected callers and actual question. Additional reads can follow a material lead.
Do not include another reviewer's conclusions. A dispute brief names the contested question and primary evidence on both sides, not who said what.

## Output and reconciliation ownership

`worker.md` § Output and ownership states what a worker emits and what it leaves to the coordinator.
The coordinator reconciles by the underlying problem and applies the dimension boundary rules.
A shared line does not prove duplicate findings, and one defect can span several locations.

## Transient evidence contract

Write the request, plan, instruction-source output, and packet before capturing the review lock.
Give workers read-only access.
Never mutate a locked packet. Carry only cited, dependency-checked results into a new review. Do not reuse a prior generalist instead of the required fresh one.
For the one authorized expansion, the only new lock input is `.cheese/age/<slug>-packet.md`. Put the complete expansion request and returned plan in it. Refresh the same lock before starting; see `fan-out.md` § Expansion. Never overwrite an input or add a separate dispatch receipt.
A production-tree change requires a new review, not a refreshed lock that makes stale findings appear current.
Leave transient artifact removal to normal `.cheese/` cleanup.

## Late evidence

Check the rejected write against the original lock. Do not delete, move, restore or edit inputs to make the lock match. Never switch slugs or replace the lock to force a write.

- **Source changed:** stop. Compare the affected finding with the current working tree, not just HEAD. Explain what is stale. A fresh review needs authorization.
- **`review evidence changed`:** name the changed paths. Stop on any new non-packet file, edit or deletion. A dispatch receipt is not a packet, even if the same data exists elsewhere.
- **Only a new `.cheese/age/<slug>-packet.md` for this slug:** run `python3 skills/age/scripts/age.pyz review-lock --slug <slug> --refresh-evidence`.
  The helper checks the source digest and prior evidence again. Only on success, cite the accepted path under `## Agent resolution`, retain the findings and retry the gated writer.

Stop on any other failure. A delivery mismatch alone does not justify dispatching the same work again.

## Evidence tools and fallbacks

Use `../../cheese/references/code-intelligence-routing.md` for backend selection.
Use symbol-aware caller and dependency queries when available; report weaker evidence when only text search is available.
Reuse supplied wiki citations before searching again.
Optional Hallouminate context can explain design intent; cite its pages and mark inference-based claims as speculating.
Use GitHub tools for PR context, or local Git and user-provided data when GitHub is unavailable.
Optional integrations follow `../../cheese/references/optional-plugins.md`; state an absence once and use the documented fallback.
No missing optional integration authorizes a fabricated source or a silent coverage claim.
