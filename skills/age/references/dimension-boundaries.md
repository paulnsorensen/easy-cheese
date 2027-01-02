# Dimension boundaries

This table is the single ownership rule for every dimension.
It decides the primary dimension when dimensions identify the same underlying defect.
Each per-dimension `Boundaries:` line points here and states no rule of its own.
The grader reconciles by the underlying defect or design problem, not by location alone.
Keep distinct problems at the same location separate, and name secondary dimensions for one overlapping problem.

Look for one primary dimension per finding. Use this table to choose the primary when dimensions overlap.

Do not infer authorship. For a written rule violation, cite the exact rule under `conventions`. For a weak test oracle, name what broken behavior still passes under `assertions`. For other concerns, name the actual behavior or maintenance cost; a style pattern alone is not a finding.

| Pair | Tiebreaker |
| --- | --- |
| correctness / telemetry | Silent failure with no logging belongs to correctness. Telemetry owns the finding once the failure is caught and only observability remains missing. |
| security / telemetry | Secrets in logs or URLs belong to security regardless of surrounding code. |
| security / correctness | A behavioral bug with an access-control consequence belongs to security. Use correctness only without a security consequence. |
| security / nih | Reinvented crypto or a security sanitizer belongs to security (higher base wins). Leave nih off to avoid downgrading a blocker through nih's missing blocker row. |
| complexity / correctness | Use complexity for a concrete maintenance cost, such as updating duplicate code in several places. Use correctness when the copies already give different results for the same required behavior. |
| complexity / nih | Use nih when a pre-existing equivalent helper or import already does the task. Use complexity when duplication adds a concrete maintenance cost and no equivalent exists. |
| assertions / correctness | A catch-all in a test belongs to assertions when it lets the wrong result pass. Use correctness for a production catch that swallows a failure. |
| nih / telemetry | Tag custom loggers as telemetry primary because it has the richer rubric. Note the nih angle in the recommendation. Do not double-tag. |
| efficiency / nih | Use nih when an import or library exists for the primitive. Use efficiency for an algorithm or concurrency choice without an available import. |
| efficiency / correctness | Tag TOCTOU as efficiency when it wastes work. Tag it as correctness when a race can produce wrong data. Split by failure mode. |
| encapsulation / complexity | Tag a parameter that leaks context or type across a boundary as encapsulation. Tag raw parameter count or threading without a boundary concern as complexity. |
| encapsulation / complexity (duplicated invariant) | Use encapsulation when duplication comes from a misplaced invariant. Use complexity when maintenance cost is the issue and no decision is misplaced. |
| complexity / encapsulation (exported special case) | Extend the `encapsulation / complexity` row above. When a threaded parameter carries a decision the producer can make (a voodoo constant), choose encapsulation because misplaced ownership causes the problem. Keep structural cost alone in complexity when no decision is misplaced. |
| spec / correctness | Emit `spec` for the broken contract commitment, plus a finding for the runtime risk in the dimension that owns it. Use `correctness` for that risk when no other dimension owns it. Cross-reference the two findings. |
| assertions / telemetry | Tests that assert on log strings belong to telemetry. |
| complexity / efficiency | Complexity owns the structural cache decision. Efficiency owns the runtime cost of redundant work. |
| conventions / spec | Use `conventions` when an explicit rule/source is violated. Use `spec` when a requested behavior or acceptance commitment is missing or contradicted. Emit both only when both claims have independent evidence. |
| conventions / complexity | Use conventions for the exact documented rule with its source and correction. Use complexity for a concrete maintenance cost without a governing rule. |
| conventions / assertions | Use `assertions` for a weak test contract. Use `conventions` only when an explicit test convention is the independently evidenced violation. |
| conventions / telemetry | Use `telemetry` for missing or malformed observability. Use `conventions` for a documented logging/metric rule whose violation is the claim. |
| altitude / complexity | Use `altitude` for a concrete owner or abstraction-placement symptom with a better placement and cost. Use `complexity` for size, parameter, pass-through, or cache shape without a placement decision. |
| altitude / encapsulation | Use `encapsulation` when the defect leaks a boundary or lifts an invariant into callers. Use `altitude` when the boundary's level or owner is the defect and the public surface remains intact. |
| altitude / spec | Use `spec` for a named approved placement that the diff contradicts. Use `altitude` for a placement concern not already fixed by the approved design. A contrary altitude observation is an explicit decision, not an automatic rewrite. |
| altitude / conventions | Use `conventions` for a documented placement rule with exact source/code evidence. Use `altitude` for a concrete placement symptom and cost when no such rule exists. |
| reframe / altitude | Use `altitude` when the same behavior must move to a better owner. Use `reframe` when a different model makes the behavior or concept unnecessary. |
| reframe / complexity | Use `complexity` for one shape defect with a local fix. Use `reframe` when one new model deletes several branches, modes, or layers; name the `complexity` findings that the reframe subsumes. |
| reframe / spec | Use `spec` for a named approved model that the diff contradicts. Use `reframe` for a new model that the approved design does not fix. A reframe of an approved design is an explicit decision, not an automatic rewrite. |
| tests / assertions | Use `tests` when no test reaches the changed behavior. Use `assertions` when a test reaches it but cannot fail on a wrong result. |
| tests / spec | Use `spec` when the spec names an acceptance check that the diff does not add. Use `tests` for a coverage gap that no spec names. |
| compat / correctness | Use `compat` for a published surface change that breaks consumers. Use `correctness` for a wrong result inside the changed code. Emit both when a break also gives a wrong result at run time. |
| compat / encapsulation | Use `encapsulation` when the surface exposes internals. Use `compat` when the surface changes in a way that breaks its consumers. |
| compat / spec | Use `spec` when the diff departs from the approved surface. Use `compat` for broken consumers whether or not a spec approves the change. Emit both when both hold. |
| scope / spec | Use `spec` when the diff adds behavior that the spec does not ask for. Use `scope` when the diff holds independent change groups, whether or not a spec names them. |
| scope / complexity | Use `complexity` for the shape of one function, file, or layer. Use `scope` for how the change set is cut. |
| dependencies / nih | Use `nih` when the diff hand-rolls a task that an available import already does. Use `dependencies` when the diff adds a package for a task that the standard library or an existing dependency already does. |
| dependencies / security | A dependency with a known vulnerability, an untrusted source, or an install-time script belongs to security. Use `dependencies` for manifest, lockfile, and import consistency. |

Architecture preference alone is not a finding. Every `altitude` row must carry its symptom, owner, better placement, and concrete cost. Every `reframe` row must carry its incidental complexity, new model, deleted concepts, and preserved behavior. A violation of an approved design remains an explicit decision to confirm or reject; it does not authorize an automatic rewrite of the design.
