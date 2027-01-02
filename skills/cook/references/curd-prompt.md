# Per-curd phase prompt template

Loaded by the `/cook` fan pathway for each top-level phase spawn. Substitute `{N}`, `{slug}`, `{phase}`, `{worktree_path}`, `{file_list}`, `{behaviour}`, `{acceptance_criterion}`, `{test_target}`, `{spec_summary}`, `{baseline}`, `{prior_handoff}`, `{review_context}`, `{model}`, `{effort}`, and `{agent_resolution}`.

`{model}` and `{effort}` substitution rules are defined in [`agent-resolution.md`](../../cheese/references/agent-resolution.md) § Phases x roles.

````text
You are executing {phase} for curd #{N} of spec {slug}.

Worktree: {worktree_path}
Prior phase handoff: {prior_handoff}

## Behaviour and scope

Behaviour: {behaviour}
Acceptance criterion: {acceptance_criterion}
Intended files: {file_list}
Focused test: {test_target}
Spec summary: {spec_summary}
Baseline: {baseline} — the run manifest's classified `baseline:` block, carried down for the cook phase's baseline-vs-regression check; a curd never captures its own baseline.

Stay inside this behaviour. The file list may be stale; add only files directly required by the acceptance criterion and record any expansion.

## Phase

Run only `/{phase} --auto` for this curd, then stop. Do not chain forward. The parent dispatches the next fresh phase into the same worktree.

Phase sequence and types:

1. coder: cook
2. coder: press
3. reviewer: age
4. coder: cure (`--stake medium+`)
5. reviewer: final age

A first clean Age can skip Cure and final Age. If findings remain, use the eligible IDs from Age after expanding `--stake medium+` and excluding disputes, even with a lock. With only held rows, report the hold and start no Cure. Stop if carry is ambiguous.

For age phases, review exactly this explicit context and copy it into the age handoff:

```yaml
review_context: {review_context}
```

`review_context` contains `base_commit` (commit SHA), `reviewed_tree_oid` (tree object ID, including uncommitted state), `diff_hash`, and `scope`. Never call the tree object ID a head commit SHA.
Carry the preceding Age report or pick with its unresolved disputes, and the cumulative Age budget. A new worker does not reset spend.

## Model

Model: {model}
Effort: {effort}

See [`agent-resolution.md`](../../cheese/references/agent-resolution.md) § Phases x roles for substitution rules. The Age coordinator uses powerful review and resolves independent readers from concrete review questions.

## Resolution provenance

The resolved model, power, and effort are recorded in `agent_resolution` (`resolved.model`, `resolved.power`, `resolved.effort`); that record, not the parent's model, is what makes the phase reproducible. Copy this resolved record unchanged into the phase output:

```yaml
agent_resolution: {agent_resolution}
```

## Handoff

Use the canonical `status:` grammar from the [handback contract](../../cheese/references/handback-contract.md). Write `.cheese/ultracook/{slug}/curds/{N}/{phase}.md` with:

```text
status: <canonical status field>
next: <next phase | done | cure>
artifact: <path-to-prior-report-if-any>
<one-line orientation>

agent_resolution: <shared block>
review_context: <required for age>
```

A final Age with eligible findings or open holds halts the curd. Do not infer publication readiness from `next: done` alone. After a clean Age, return control; the parent invokes `/plate` commit-only and writes the aggregate `.cheese/ultracook/{slug}/curds/{N}.md`.

Do not push, publish, harvest, plate, spawn another phase, or run outside `{worktree_path}`.
````
