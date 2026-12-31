# Handoff branch menus

Apply the [execution gate](../SKILL.md#execution-gate). Already selected? Skip the reprint and menu.

After a save, and before any Cook menu or Cook offer, print the rows with an `AD-` id at step 2 and step-3 rows shown while the setting was take the lead, each with its id, requirement, and alternative. Then give one line with the count of recorded (step-1) choices and the spec path.

This menu is the one approval before a build. Show one recommended plan: scope, exclusions, curds in dependency order, checks and PR grouping. Wait once. Follow [Handoff](../SKILL.md#handoff) for dispatch and flags. Bound work needs the ready `/cook --auto --result "$RESULT_PATH"` from [finalization](curdle.md#finalization); never fall back to standalone.

Show only the sizing digest's branch, subject to user limits:

**Decomposable specs (`mode: parallel`):**

- **Run the full pipeline** *(recommended)* — parallel when disjoint, otherwise linear. Plate publishes the selected layout.
- **Implement one phase at a time** — use `--safe`.
- **Stop** — dispatch none; leave the spec for later.

**Non-decomposable, high-blast-radius specs (`mode: linear`, verdict `high` only):**

- **Run the full pipeline in fresh-context isolation** *(recommended)* — behavior work continues `cook (Press loop) → age → cure → age → cure → age → plate`; non-behavior work skips Press.
- **Implement one phase at a time** — use `--safe`.
- **Compact and resume by hand** — no dispatch. Resume a fresh spec by explicit path; `/cheese --continue` scans phase handoffs.
- **Stop** — dispatch none; leave the spec for later.

**Non-decomposable, low- or medium-blast-radius specs (`mode: null`):**

- **Implement, review, and open the PR** *(recommended)*.
- **Implement one phase at a time** — use `--safe`.
- **Research more first** — `/briesearch`.
- **Stop** — dispatch none; leave the spec for later.

`mode: parallel|linear` selects fresh-context Cook execution; `mode: null` selects the smaller in-session path.
