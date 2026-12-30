# complexity

Look for functions over budget: 40 lines, 4 parameters, or 3 nesting levels. Look for files over 300 lines that grew. Look for speculative abstractions, redundant state, parameter sprawl, and stringly-typed code. Look for explanatory-renaming comments. Look for special cases layered on shared infrastructure when generalising the underlying mechanism costs less. Treat this as a bandaid-depth fix. Also look for abstractions whose interfaces cost more than they hide. Examples include pass-through methods, pass-through variables, adjacent layers that restate one abstraction, and wrapper types that forward every call.

For duplication or dead code, name the concrete maintenance or comprehension cost. If the code yields a wrong result, use the corresponding behavior rubric instead. Do not report a pattern without a concrete cost.

| Base | Trigger |
| --- | --- |
| `high` | Assign `high` to a god function at 3× budget, parameter sprawl through 3+ layers when intermediate layers read or transform it, or a new god module in this diff |
| `high` | Assign `high` to a **shallow layer** when a new module, class, or layer exposes an interface nearly as large as the functionality it hides. Callers must still know the internals to use it correctly. |
| `medium` | Assign `medium` to 2× budget, a generic helper with one user, redundant cached state, or duplication that requires the same fix in multiple places |
| `medium` | Assign `medium` to a **pass-through method** that forwards an unchanged signature without functionality. Also assign it to a **pass-through variable** threaded through 3+ layers to reach one consumer when intermediate layers do not read it. Assign it to adjacent layers whose abstractions are the same. |
| `low` | Assign `low` to a few lines over budget, a mildly speculative abstraction, or dead code that makes a reachable path harder to follow |

`structural` looks like: New code keeps landing in a god module. Each addition compounds untangling cost.

Look for a method body that makes one delegating call with an unchanged or nearly unchanged signature. Look for a parameter that exists only to reach the next call. Look for adjacent layers whose method names map 1:1. Look for a class whose public method count approaches its count of non-delegating statements. Treat dispatchers as the deliberate exception. A dispatcher routes to different implementations by type or key, so it does real work.

The diff can extend an inherited god function or parameter sprawl by a few lines. Grade the function as it now stands, not only the added lines.

Boundaries: `dimension-boundaries.md` owns every ownership rule. Read that table before you assign a dimension.

Complexity has no default `blocker` row. A base `high` finding with `fix-cost-later: structural` still reaches `blocker` after the `+1` compounding bump. The phrase "No blocker row" means no base blocker. It does not mean complexity caps at high.

**The budget is a smell trigger, not a target.** Do not split a coherent function into shallow pieces just to stay under 40 lines. That split creates a `complexity` finding. Grade the resulting call depth and interface cost, not only the line count. When a function exceeds the budget but has no clean decomposition, grade it clean and record why. Fire budget rows only when an available decomposition leaves each piece independently understandable.

Use one of these recommendation shapes:

- "Extract `<sub-function>`"
- "Inline `<one-call helper>`"
- "Derive `<value>` instead of caching"
- "Replace `<string>` with `<enum>`"
- "Replace `<vague-name>` with `<concrete-name>`"
- "Inline `<pass-through>` into its caller"
- "Collapse `<layer-a>` and `<layer-b>` — same abstraction twice"
- "Pass `<context-object>` instead of threading `<param>` through 3 layers"
- "Keep `<function>` whole — the split to meet budget fragments one abstraction"
