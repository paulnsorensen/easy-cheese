# Shared context packet

The coordinator builds one packet at `.cheese/age/<slug>-packet.md` before the review lock.
Save the contextual request and returned plan beside it.
Do not add a preliminary classifier or mandatory context agent.
Reuse evidence gathered while identifying the review target.
Rebuild the packet on each review. Cached ast-grep rules are queries, not results.

## Components

1. **Target and requirement** — Identify the exact diff or overall scope, source snapshot, and located specification or issue. State when no specification exists. For a specification, include its fired `leverage:` triggers.
2. **Component roles** — Include relevant dependency manifests and the component/path map. Distinguish library exports, application entry points, tests, build systems, and documentation.
3. **Shared impact evidence** — Include changed symbols, caller and callee relationships, affected contracts, and relevant enclosing functions. Collect these once with the selected code-intelligence backend. Include the factual change inventory, requirement mapping, and unresolved scope questions from scope interrogation.
4. **Project-helper index** — Detect source roots from manifests or changed paths. Find task-relevant existing helpers such as sanitization, validation, escaping, retry, and logging mechanisms.
5. **Instruction sources** — Include review-instructions output with source identities, scope, hashes, and line citations. Distinguish collected candidates from host-supplied active instructions. Report unresolved authority or unavailable sources explicitly.
6. **Context and plan** — Include subject applicability, risk evidence, policy version, input digest, assignments, capability restrictions, and dispatch batches. A zero workload weight never removes a path from relevance analysis.
7. **Rubrics and severity** — Name `worker.md`, `grading.md`, `dimensions.md`, and each primary `dimension-<name>.md` file in the packet and in each grading prompt. Do not copy rubric text into the packet.
8. **Output and ownership** — Name `worker.md` § Output and ownership and `dimensions.md` § Finding form. They carry the per-finding format, `also-relevant-to`, `invariants`, and the worker rules of the reconciliation contract below.

## Primary rubric map

`worker.md` § Primary rubric map maps each subject to its primary dimensions.
Use it to choose the rubric files for grading. A binding-only reader returns evidence without grading.

## Evidence views

Conventions, altitude, and reframe receive the whole-change orientation and component relationships.
Other workers receive their assigned targets and the relevant shared evidence sections.
Workers may inspect additional code when evidence requires it; target scopes are starting points, not excuses to miss affected callers.
A security assignment names its trust boundary, not every test file in the repository.
The altitude view includes the owning component and immediate consumers so it can evaluate solution placement.
The reframe view includes the enclosing module and the abstractions it already provides so it can find a new model that deletes complexity.
Resolve unmapped areas inline unless the plan and remaining budget authorize a separate check.

## Output and reconciliation ownership

`worker.md` § Output and ownership states what a worker emits and what it leaves to the coordinator.
The coordinator reconciles by the underlying problem and applies the dimension boundary rules.
A shared line does not prove duplicate findings, and one defect can span several locations.

## Transient evidence contract

Write the request, plan, instruction-source output, and packet before capturing the review lock.
Give workers read-only access.
Never mutate or reuse a locked packet. Carry only cited, dependency-checked results from a completed report into a new packet.
If new observations require replanning, preserve the prior plan and record the changed context.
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
