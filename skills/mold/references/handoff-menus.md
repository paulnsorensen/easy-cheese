# Handoff branch menus

Check the [execution gate](../SKILL.md#execution-gate) first. If the user already selected the plan, skip the reprint and menu. Return the validated inputs to the calling Cook or start the selected route once. Never dispatch from a save alone.

**When a decision is still needed:** After a save, and before any Cook menu or Cook offer, print the choices that were shown. Shown choices are the rows with an `AD-` id at step 2, plus the step-3 rows shown while the setting was take the lead. Print each one with its id, requirement, and alternative. Then print one line with the count of recorded (step-1) choices and the spec path.

This menu is the one approval before a build. Show it once with one recommended execution plan: scope and exclusions, curds in dependency order, checks and PR grouping. Do not ask the user to approve routine splits or sequencing separately. Wait for their choice, then start the selected route without another menu. The `curd-count` digest guides sizing; it does not grant execution authority.

- A `ready` finalization result carries `request_id`, `spec_ref`, `planner_result_ref`, `plan_ref`, exact `coverage`, and a retained `result_path`.
- A `saved-not-ready` result carries unmet requirements and holds, not runnable bound inputs. Show each item. Do not dispatch bound execution. A separate clear standalone task may use `/cook --spec "$SPEC"` only when Cook's fast-path conditions hold and the user explicitly requests that route.
- For a ready bound result, use the printed `command` (`/cook --auto --result "$RESULT_PATH"`). For standalone work, use `/cook --auto --spec "$SPEC"`. To stop between phases, replace `--auto` with `--safe`. The host passes the ready refs to `execute_bound_plan` and validates them before writer dispatch.

When offering Cook, render only the branch selected by the sizing digest's `mode`. Respect any explicit limits:

**Decomposable specs (`decomposable: true`, `candidate_curds ≥ 2`, `mode: parallel`):**

- **Run the full pipeline (parallel fan-out when disjoint, else linear)** *(recommended)* — Cook uses plan curds to select parallel or linear execution; `/plate` publishes the selected ordinary or stacked layout.
- **Implement one phase at a time** — use `--safe`.
- **Stop** — dispatch none; leave the spec for later.

**Non-decomposable, high-blast-radius specs (`decomposable: false`, verdict `high` only, `mode: linear`):**

- **Run the full pipeline in fresh-context isolation** *(recommended)* — behavior work continues `cook (Press loop) → age → cure → age → cure → age → plate`; non-behavior work skips Press.
- **Implement one phase at a time** — use `--safe`.
- **Compact and resume by hand** — dispatch none; clear context, then run the command. `/cheese --continue` scans phase handoff slugs, so a fresh spec must be resumed through its explicit path.
- **Stop** — dispatch none; leave the spec for later.

**Non-decomposable, low- or medium-blast-radius specs (`decomposable: false`, verdict `low` or `medium`, `mode: null`):**

- **Implement, review, and open the PR** *(recommended)* — use the command above.
- **Implement one phase at a time** — use `--safe`.
- **Research more first** — `/briesearch`.
- **Stop** — dispatch none; leave the spec for later.

`mode: parallel|linear` selects fresh-context Cook execution; `mode: null` selects the smaller in-session path.
