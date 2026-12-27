import json
import re
from pathlib import Path
from typing import cast

ROOT = Path(__file__).resolve().parents[2]


def read(path: str) -> str:
    return (ROOT / path).read_text()


def test_plate_owns_commit_stack_and_review_shape_policy() -> None:
    skill = read("skills/plate/SKILL.md")
    topology = read("skills/plate/references/topology.md")
    stacks = read("skills/plate/references/stacks.md")
    credits = read("README.md").split("## Credits", maxsplit=1)[1]
    attribution_url = "https://jeff.sarn.at/blog/structuring-changes-with-the-code-reviewer-in-mind"
    flat_topology = " ".join(topology.split())
    assert "name: plate" in skill
    assert "\nmodel:" not in skill
    assert "commit-only" in skill.lower()
    assert "cohesive review unit" in topology
    assert "Proceed without asking" in topology
    assert "each later part depends on an earlier part" in topology
    assert "never decides the shape on its own" in topology
    assert "exceeds roughly 400 changed code lines" in topology
    assert "**semantics-altering**" in topology
    assert "**semantics-preserving**" in topology
    assert attribution_url in credits
    assert attribution_url not in skill
    assert attribution_url not in topology
    assert "worktree-agent-repair-" in topology
    assert "A diff containing both is never one review unit" in flat_topology
    assert "changes an externally observable" in flat_topology
    assert "inherit its layer" in " ".join(stacks.split())
    assert "## Attribution" not in skill
    assert "Structuring Changes With The Code Reviewer in Mind" in credits
    assert "project-specific extensions" in " ".join(credits.split())
    assert "explicit user choice" in topology
    assert "It is authoritative" in topology
    assert "Never manufacture a boundary" in flat_topology
    assert "before any commit" in topology
    assert "It does not ask the user" in topology
    assert "Existing PR" in skill
    assert "detect its ordinary or stacked topology" in topology
    # The review-shape policy is one hop away, never duplicated in the core body.
    assert "semantics-altering" not in skill
    assert "plate-layout" not in skill


def test_plate_topology_decides_every_shape_without_a_question() -> None:
    """Topology resolves single, independent, or stacked PRs and never asks."""
    topology = read("skills/plate/references/topology.md")
    flat = " ".join(topology.split())
    assert "```yaml" not in topology
    assert "plate-layout" not in topology
    assert "## Answer normalization" not in topology
    table = topology.split("| Evidence | Shape |", maxsplit=1)[1].split("\n\n", maxsplit=1)[0]
    rows = [line for line in table.splitlines() if line.strip().startswith("| ")][1:]
    row_shapes = [row.split("|")[2].strip() for row in rows]
    assert "`diamond_stack` is allowed only when an explicit choice names it" in flat
    assert [shape.split("`")[1] for shape in row_shapes] == [
        "single",
        "single",
        "orthogonal_flat",
        "stacked_linear",
        "stacked_linear",
        "single",
    ]
    assert "Merge parts that edit the same hunks into one part" in flat
    assert "joins the part whose source generates it" in flat
    assert "Never stack parts that do not depend on each other" in flat
    assert "With no clean boundary, choose `single`" in flat
    assert "Write `Plated as <shape>: <reason>` in the PR body only." in flat
    assert "map a legacy `stacked` shape to `stacked_linear`" in flat


def test_plate_keeps_routine_layout_narration_out_of_chat() -> None:
    skill = " ".join(read("skills/plate/SKILL.md").split())
    assert "Do not announce or explain the chosen PR layout in progress updates or completion reports unless the user asks." in skill


def test_plate_repair_topology_requires_run_branch_and_one_overlap_rule() -> None:
    # The repair section is its own reference; `topology.md` names the branch trigger.
    assert "[`repair-topology.md`](repair-topology.md)" in read("skills/plate/references/topology.md")
    repair_reference = read("skills/plate/references/repair-topology.md")
    repair = repair_reference.split("# Repair-worktree topology", maxsplit=1)[1]
    flat = " ".join(repair.split())
    assert "The repair handoff must carry `run_branch`" in flat
    assert "Halt at `topology` when `run_branch` is absent" in flat
    assert "A missing field is not evidence of a deleted branch" in flat
    assert "git diff --name-only --find-renames" in repair
    assert "git diff --numstat" in flat
    assert "Count a rename as its changed lines only" in flat
    assert "Count a binary path as one changed line" in flat
    assert "git rev-parse --verify <run-branch>" in flat
    # Cook owns the harvest command. Plate routes to it rather than naming
    # scripts/cook, which the skill-reference gate forbids in a plate document.
    assert "Cook owns the harvest command" in flat
    assert "cook/references/quality-gates.md" in flat
    assert "scripts/cook" not in repair
    # Never the non-existent `worktree_harvest` function.
    assert "worktree_harvest" not in repair


def test_plate_allows_the_independent_pr_reference_on_each_route_that_names_it() -> None:
    # `topology.md` sends two routes to `independent-prs.md`: the `orthogonal_flat` shape,
    # and the independent parts beside a `stacked_linear` chain.
    topology = " ".join(read("skills/plate/references/topology.md").split())
    assert "Publish each independent part through `independent-prs.md`" in topology
    rule = next(line for line in read("skills/plate/SKILL.md").splitlines() if "independent-prs.md" in line)
    assert "`orthogonal_flat`" in rule
    assert "excludes from a stack" in rule
    scope = " ".join(read("skills/plate/references/independent-prs.md").split())
    assert "the independent parts that `topology.md` excludes from a stack" in scope


def test_plate_final_writing_gate_precedes_publication() -> None:
    skill = read("skills/plate/SKILL.md")
    durable = read("skills/plate/references/durable-writes.md")
    assert skill.index("Final writing gate") < skill.index("`just check`")
    assert "wiki-ingest" in durable
    assert "docs/adr/" in durable
    assert "{target, backend, verified}" in durable
    assert "read back" in durable.lower()
    assert "halt" in durable.lower()
    assert ".cheese" in durable and "unstaged" in durable
    assert "bottom/common branch" in durable


def test_plate_records_durable_flags_without_a_caller() -> None:
    """A direct `/plate` has no publisher that ran the write-back first."""
    durable = read("skills/plate/references/durable-writes.md")
    inventory = durable.split("## Inventory", maxsplit=1)[1].split("\n## ", maxsplit=1)[0]
    assert "Read `durable_flags:` from `.cheese/cook/<slug>.md` and `.cheese/age/<slug>.md`" in inventory
    assert "Add each entry that records durable knowledge as a required item" in inventory
    assert "Skip `none`, a note about review coverage, and each entry that the caller or the wiki already records." in inventory
    # A stacked publication loads `stacks.md`, so its layer gate must name the inventory.
    stacks = read("skills/plate/references/stacks.md")
    assert "Run the final writing gate for that layer by `durable-writes.md`" in stacks


def test_plate_hard_gate_defines_its_context_and_status_matrix() -> None:
    """The `/hard-cheese` seam needs a validated context and every gate status."""
    skill = read("skills/plate/SKILL.md")
    durable = read("skills/plate/references/durable-writes.md")
    gate = skill.split("## Hard gate", maxsplit=1)[1].split("\n## ", maxsplit=1)[0]
    flat_gate = " ".join(gate.split())
    for field in ("artifacts", "inventory", "tracked_diff_digest", "gate"):
        assert f"`{field}`" in durable, field
    assert "Halt when a field is missing" in durable
    assert "Do not reuse a digest from an earlier state" in durable
    assert "tracked artifact diff digest" in flat_gate
    for status, response in (
        ("`PASS`", "Continue to publication"),
        ("`LOGGED`", "Record the logged findings"),
        ("`ERROR`", "Ask the user before you publish"),
        ("`FAILED`", "Halt at `quality gate`"),
    ):
        assert status in gate, status
        assert response in gate, response


def test_plate_loads_one_reference_at_a_time_in_a_named_sequence() -> None:
    skill = read("skills/plate/SKILL.md")
    section = skill.split("## Classify, then load one reference", maxsplit=1)[1]
    flat = " ".join(section.split())
    assert "Load one reference at a time" in flat
    assert "Load each reference alone. Close it before you load the next one." in flat
    topology = flat.index("Load `references/topology.md`")
    execution = flat.index("Load `references/ordinary-pr.md` for the `single` or `orthogonal_flat` shape")
    provider = flat.index("Load exactly one provider reference")
    assert topology < execution < provider
    # Stack inspection without a requested change leaves Plate for the `gh` CLI.
    assert "Create, sync, restack, submit, recover, or explicitly ship a stack" in skill
    assert (
        "Route a stack inspection request without a requested change out of `/plate` to the `gh` CLI."
        in flat
    )


def test_plate_sends_github_only_work_to_the_gh_cli_not_a_gh_skill() -> None:
    """No `/gh` skill ships; GitHub-only work leaves Plate for the `gh` CLI."""
    retired_skill = re.compile(r"(?<![\w$./-])/gh\b")
    for path in sorted((ROOT / "skills" / "plate").rglob("*.md")):
        assert not retired_skill.search(path.read_text()), path
    skill = read("skills/plate/SKILL.md")
    guard = skill.split("## Routing guard", maxsplit=1)[1].split("\n## ", maxsplit=1)[0]
    flat_guard = " ".join(guard.split())
    assert "are outside `/plate`" in flat_guard
    assert "Use the `gh` CLI directly when no local publication transaction is necessary." in flat_guard


def test_plate_routes_tools_and_reports_a_scannable_completion_record() -> None:
    skill = read("skills/plate/SKILL.md")
    assert "## Tool routing" in skill
    assert "Git and GitHub" in skill
    assert "code-intelligence backend" in skill
    assert "/wiki-ingest" in skill

    completion = skill.split("## Completion", maxsplit=1)[1]
    block = completion.split("```json\n", maxsplit=1)[1].split("\n```", maxsplit=1)[0]
    record = cast(dict[str, object], json.loads(block))
    assert set(record) == {
        "mode",
        "topology",
        "provider",
        "artifacts",
        "gate",
        "commits",
        "pr_plan",
        "prs",
        "risk",
    }
    artifacts = cast(list[object], record["artifacts"])
    gate = cast(dict[str, object], record["gate"])
    assert record["mode"] == "new-pr"
    assert cast(dict[str, object], artifacts[0])["verified"] is True
    assert gate["result"] == "pass"
    assert "Topology preflight" in completion
    assert 'gate: {"command": "n/a", "result": "n/a"}' in completion
    assert "scripts/plate.pyz validate-publication" in completion
    assert "scripts/plate.pyz stack-tools" in skill


def test_plate_stack_references_preserve_absorbed_behavior_and_safety() -> None:
    bodies = {
        name: read(f"skills/plate/references/{name}.md")
        for name in ("gt", "git-town", "gh-stack")
    }
    # Each provider must prohibit the bare Git recovery command by name and
    # name its own continue/abort pair. A reference that merely mentions
    # `git rebase --continue` as the recovery path would satisfy a bare
    # substring check, so assert the prohibition and the replacement.
    prohibitions = {
        "gt": "A bare `git rebase --continue` is never the recovery path",
        "git-town": "A bare `git rebase --continue` is never correct",
        "gh-stack": "Do not run `git rebase --continue`.",
    }
    recoveries = {
        "gt": ("gt continue", "gt abort"),
        "git-town": ("git town continue", "git town undo"),
        "gh-stack": ("gh stack rebase --continue", "gh stack rebase --abort"),
    }
    for name, body in bodies.items():
        assert "git add -A" not in body
        assert "git add ." not in body
        assert "--no-verify" not in body
        assert "git commit --amend" not in body
        assert "git rev-parse --git-dir" in body
        assert ".git/" not in body
        recovery = body.split("## Conflict recovery", maxsplit=1)[1].split(
            "\n## ", maxsplit=1
        )[0]
        flat_recovery = " ".join(recovery.split())
        assert prohibitions[name] in flat_recovery, name
        for command in recoveries[name]:
            assert f"`{command}`" in flat_recovery, (name, command)
        assert "git rebase --continue" not in flat_recovery.replace(
            prohibitions[name], ""
        ), name

    graphite = bodies["gt"]
    for command in ("gt modify", "gt split", "gt absorb", "gt pop", "gt undo"):
        assert command in graphite
    for behavior in ("frozen", "gt unfreeze", "gt trunk --add", "--no-interactive"):
        assert behavior in graphite

    git_town = bodies["git-town"]
    for behavior in (
        "git town ship",
        "--prototype",
        "sync --all",
        "sync --detached",
        "sync --prune",
        "branchtype",
        "--non-interactive",
    ):
        assert behavior in git_town

    gh_stack = bodies["gh-stack"]
    for behavior in (
        "--remote origin",
        "submit --auto",
        "gh-stack-verify",
        "GitHub API failure",
        "Invalid arguments",
    ):
        assert behavior in gh_stack
    for stale_flag in ("`init --prefix", "`init --numbered"):
        assert stale_flag not in gh_stack
    assert "deprecated hidden `init --adopt`" in gh_stack


def test_gh_stack_enablement_is_preflighted_not_discovered_on_mutation() -> None:
    gh_stack = read("skills/plate/references/gh-stack.md")
    stacks = read("skills/plate/references/stacks.md")
    flat = " ".join(gh_stack.split())

    assert "no documented preflight" not in gh_stack
    assert 'gh api --include "repos/{owner}/{repo}/stacks"' in gh_stack
    assert 'gh api --include "repos/{owner}/{repo}/stacks"' in stacks
    assert "run it before the first stack mutation" in flat
    for status, verdict in (
        ("`2xx`", "Stacked PRs enabled"),
        ("`404`", "Repository enablement requirement"),
        ("`401`, `403`", "Authentication or authorization failure"),
    ):
        assert status in gh_stack
        assert verdict in gh_stack
    assert "Proceed only with `available`" in flat
    assert "| 4 | GitHub API failure |" in gh_stack
    assert "| 9 | Stacked PRs unavailable |" in gh_stack
    assert "`not-enabled` (preflight `404`)" in stacks


def test_gh_stack_publication_rejects_wrong_trunk_and_false_success() -> None:
    gh_stack = read("skills/plate/references/gh-stack.md")
    flat = " ".join(gh_stack.split())

    assert "gh-stack-preflight" in gh_stack
    assert "remote-tracking value such as `origin/main`" in flat
    assert "warning, HTTP failure, or non-zero exit fails publication" in flat
    assert "gh-stack-run" in gh_stack
    assert "gh-stack-verify" in gh_stack
    for field in ("base", "head", "state", "ordered PR numbers", "head refs"):
        assert field in gh_stack


def test_gh_stack_wrong_trunk_recovery_preserves_pr_identity_or_halts() -> None:
    recovery = (
        read("skills/plate/references/gh-stack.md")
        .split("## Wrong-trunk recovery", maxsplit=1)[1]
        .split("\n## ", maxsplit=1)[0]
    )
    flat = " ".join(recovery.split())

    for sensitive in ("merged", "queued", "auto-merge", "not open"):
        assert sensitive in flat
    assert "same number and head" in flat
    assert "same branches, bottom to top" in flat
    assert "Do not create replacement PRs automatically" in flat


def test_gh_stack_partly_merged_stack_recovery_reimports_and_restacks() -> None:
    gh_stack = read("skills/plate/references/gh-stack.md")
    assert "- [Partly merged native stack](#partly-merged-native-stack)" in gh_stack
    recovery = gh_stack.split("## Partly merged native stack", maxsplit=1)[1].split(
        "\n## ", maxsplit=1
    )[0]
    flat = " ".join(recovery.split())

    # Stale local tracking: re-import the whole remote stack from its top PR.
    assert "local stack composition differs from remote" in flat
    assert "is already part of a stack" in flat
    assert "guarded `gh stack unstack --local`" in flat
    assert "`gh stack checkout <top-PR-URL>`" in flat
    # `rebase` loses the base after a squash merge: restack manually.
    assert "could not determine the previous base" in flat
    assert "old head SHA" in flat
    assert "before any change" in flat
    assert "`git rebase --onto <new-parent> <old-parent-head-SHA> <branch>`" in flat
    assert "bottom to top" in flat
    assert "guarded `gh stack push --remote origin`" in flat
    # The manual restack never resumes a provider rebase with bare Git.
    assert "git rebase --continue" not in flat
    assert "`git rebase --abort`" in flat
    # A branch checked out in two worktrees belongs to the environment owner.
    assert "checked out in multiple worktrees" in flat
    assert "environment-owned" in flat

    conflict = gh_stack.split("## Conflict recovery", maxsplit=1)[1].split(
        "\n## ", maxsplit=1
    )[0]
    assert "[Partly merged native stack](#partly-merged-native-stack)" in conflict
    lower_layer = gh_stack.split("### Update a lower layer", maxsplit=1)[1].split(
        "\n### ", maxsplit=1
    )[0]
    assert "[Partly merged native stack](#partly-merged-native-stack)" in lower_layer


def test_plate_stack_flow_is_per_layer_and_metadata_is_resolved() -> None:
    skill = read("skills/plate/SKILL.md")
    stacks = read("skills/plate/references/stacks.md")
    provider = stacks.index("Select the configured provider")
    lineage = stacks.index("Create or adopt provider lineage")
    layer_gate = stacks.index("Run the final writing gate for that layer")
    submit = stacks.index("Submit the complete chain")
    assert provider < lineage < layer_gate < submit
    assert "the clean parts from `topology.md`" in stacks
    assert "bottom/common layer" in stacks
    assert "git rev-parse --git-dir" in stacks
    assert ".git/" not in stacks
    assert ".git/" not in skill
    # The per-layer transaction lives in the stack reference; the core body only
    # points at it, so the generic transaction is never mistaken for it.
    assert "Select the configured provider" not in skill
    assert "per-layer transaction in `references/stacks.md`" in skill


def test_plate_routing_guard_rejects_review_and_read_only_github_work() -> None:
    skill = read("skills/plate/SKILL.md")
    guard = skill.split("## Routing guard", maxsplit=1)[1].split("\n## ", maxsplit=1)[0]
    flat = " ".join(guard.split())
    # The guard runs before a mode is selected, so it precedes the mode table.
    assert skill.index("## Routing guard") < skill.index("## Classify, then load one reference")
    assert "never computes a review surface for its own sake" in flat
    assert "Review is `/age`" in flat
    assert "leaves `/plate` before any mode is selected" in flat
    assert "routing it here is a plate-owned failure" in flat
    assert "require explicit user authorization" in flat


def test_plate_mode_table_maps_each_mode_to_exactly_one_reference() -> None:
    skill = read("skills/plate/SKILL.md")
    table = skill.split("## Classify, then load one reference", maxsplit=1)[1]
    rows = [
        line
        for line in table.split("\n## ", maxsplit=1)[0].splitlines()
        if line.startswith("| ") and not line.startswith("| ---") and "| Mode |" not in line
    ]
    loads = {}
    for row in rows:
        cells = [cell.strip() for cell in row.strip("|").split("|")]
        assert len(cells) == 3, row
        mode, _trigger, load = cells
        targets: set[str] = set(cast(list[str], re.findall(r"references/([A-Za-z0-9_.\-]+\.md)", load)))
        assert len(targets) == 1, f"{mode} must name exactly one reference, got {targets}"
        target = targets.pop()
        assert (ROOT / "skills/plate/references" / target).is_file()
        loads[mode] = target

    assert loads == {
        "Commit-only": "durable-writes.md",
        "Topology preflight": "topology.md",
        "New PR": "topology.md",
        "Existing PR": "ordinary-pr.md",
        "Stack maintenance": "stacks.md",
    }
    assert "Do not read the others." in skill
    # Provider files are reached from stacks.md, never selected by the table.
    for provider in ("gt.md", "git-town.md", "gh-stack.md"):
        assert provider not in "".join(rows)


def test_plate_durable_write_sequence_is_canonical_and_op_shaped() -> None:
    durable = read("skills/plate/references/durable-writes.md")
    skill = read("skills/plate/SKILL.md")
    flat = " ".join(durable.split())
    sequence = durable.split("## Canonical write sequence", maxsplit=1)[1]
    fresh = sequence.index("Fresh tagged read")
    write = sequence.index("One stale-safe write")
    readback = sequence.index("Diff read-back")
    assert fresh < write < readback
    assert "Never reuse a tag, a line number, or a file body captured earlier" in flat
    assert "carries only the exact unique `old` string and its `new` replacement" in flat
    assert "never `start`/`end` line numbers" in flat
    assert "Mixing the two op shapes is a malformed write" in flat
    assert "a call-shape defect owned by this skill, not a backend outage" in flat
    assert "never retry with the stale tag" in flat
    assert "never fall back to a shell redirect or a host editor" in flat
    # The core body points at the sequence instead of restating it.
    assert "fresh tagged read, one stale-safe write, diff read-back" in " ".join(skill.split())
    assert "Canonical write sequence" not in skill


def test_plate_halt_vocabulary_is_fixed_and_splits_ownership() -> None:
    skill = read("skills/plate/SKILL.md")
    halting = skill.split("## Halting", maxsplit=1)[1].split("\n## ", maxsplit=1)[0]
    flat = " ".join(halting.split())
    steps = cast(
        list[str],
        re.findall(r"`([a-z/ ]+)`", flat.split("Name the step with exactly one of:")[1]),
    )
    assert steps[:7] == [
        "classify",
        "topology",
        "durable write",
        "quality gate",
        "stage/commit",
        "publish",
        "terminal validation",
    ]
    assert "Every halt names the mode, the failed step, and who owns the failure" in flat
    assert "**Plate-owned**" in halting
    assert "**Environment-owner**" in halting
    assert "Fix the call shape or the routing, then retry that step" in flat
    assert "Never retry it as if the call shape were wrong" in flat
    assert "never weaken a gate, stage unnamed paths, or skip read-back" in flat
    assert "halt at `quality gate`. Then fix the work" in flat
    # Prose and contract assertions only -- no telemetry backend.
    for backend in ("otel", "OpenTelemetry", "span", "metric", "emit "):
        assert backend not in halting


def test_plate_replay_evals_cover_malformed_writes_and_review_surface() -> None:
    evals = cast(
        dict[str, object], json.loads(read("skills/plate/evals/evals.json"))
    )
    cases = cast(list[dict[str, object]], evals["evals"])
    ids = [case["id"] for case in cases]
    assert len(ids) == len(set(ids))
    by_id = {case["id"]: case for case in cases}

    malformed = by_id[16]
    assert malformed["name"] == "malformed-durable-write"
    assert "replace_text" in cast(str, malformed["prompt"])
    expected = cast(str, malformed["expected_output"])
    assert "durable write" in expected
    assert "plate-owned" in expected
    assert "never start/end" in expected
    assert "fresh tagged read" in expected
    assert "diff read-back" in expected
    assert "backend outage" in expected

    review = by_id[17]
    assert review["name"] == "review-surface-request"
    surface = cast(str, review["expected_output"])
    assert "classify" in surface
    assert "plate-owned" in surface
    assert "/age" in surface
    assert "never computes a review surface for its own sake" in surface


def test_ultracook_preflights_parallel_publication_before_commits() -> None:
    # The /ultracook skill is removed; the preflight mechanics it used to
    # document live in cook/SKILL.md's `## Fan pathway`, trimmed out to
    # cook/references/*.md. The PR planner template shares that directory and
    # is asserted on its own below, so it stays out of the prose corpus.
    cook_dir = ROOT / "skills" / "cook"
    planner_path = cook_dir / "references" / "pr-planner-prompt.md"
    skill = read("skills/cook/SKILL.md") + "".join(
        p.read_text()
        for p in sorted((cook_dir / "references").glob("*.md"))
        if p != planner_path
    )
    schema = read("skills/cook/references/manifest-schema.json")
    plan_schema = read("skills/cook/references/pr-plan-schema.json")
    planner = read("skills/cook/references/pr-planner-prompt.md")

    preflight = skill.index("Publication topology preflight")
    seed = skill.index("**Seed (coder).**")
    assert preflight < seed
    assert "before Phase 1 seed or any worker commit" in skill
    assert "(../../plate/references/topology.md)" in skill
    assert "orthogonal_flat" not in skill
    assert "do not decide twice" in skill
    assert '"plate_layout"' in schema
    assert '"single", "stacked"' in schema
    assert "explicit choice or topology decision" in schema
    # The pr-plan reference JSON is generated from the registered v1 contract:
    # the v1 root, never `plate_layout`.
    assert '"plate_layout"' not in plan_schema
    assert '"target_branch"' in plan_schema
    assert '"$id":"https://schemas.easy-cheese.dev/pr-plan"' in plan_schema
    # AC-9: the planner prompt describes the v1 root and never instructs the
    # agent to emit `plate_layout` in the document.
    assert "contract_version" in planner
    assert "target_branch: main" in planner
    assert "plate_layout: single | stacked" not in planner
    assert "read `skills/plate/references/topology.md`" in planner
    assert "Do not decide from your own criteria." in planner
    assert "| `orthogonal_flat` |" not in planner
    assert "~400" not in planner
    # The planner receives the resolved shape, not only the binary layout.
    assert "Pass both values to the PR planner as `{plate_layout}` and `{shape}`." in skill
    assert "Emit `shape: {shape}` when `{shape}` is set." in planner


def test_publishers_leave_the_topology_to_plate() -> None:
    age = read("skills/age/references/handoff-detail.md")
    cook = read("skills/cook/references/auto-mode.md")
    assert "`/plate` decides the topology without asking the user" in age
    assert "Otherwise it decides the shape without asking." in cook
    for text in (age, cook, read("skills/cure/SKILL.md")):
        assert "orthogonal_flat" not in text


def test_plate_routes_review_to_age_from_both_sides() -> None:
    """The Plate-to-Age ownership edge, asserted on the producer and consumer."""
    skill = read("skills/plate/SKILL.md")
    age = read("skills/age/SKILL.md")
    evals = cast(dict[str, object], json.loads(read("skills/plate/evals/evals.json")))
    by_name = {
        cast(str, case["name"]): case
        for case in cast(list[dict[str, object]], evals["evals"])
    }

    # Producer: Plate refuses the review and names the owner.
    guard = skill.split("## Routing guard", maxsplit=1)[1].split("\n## ", maxsplit=1)[0]
    assert "`/plate` never performs code-quality review." in guard
    assert "It never computes a review surface for its own sake." in guard
    assert "Review is `/age`" in guard
    assert (
        "Review work for `/age` or GitHub work outside publication is a Plate-owned routing error"
        in skill
    )

    # Consumer: Age owns the review and defaults to the current working diff.
    assert "name: age" in age
    assert "Review a diff, PR, branch, or path" in age
    assert "Review the current working diff." in age
    assert "Do not apply fixes. Route them to /cure." in age

    # The seam's failure mode halts at `classify`, not at a review verdict.
    surface = cast(str, by_name["review-surface-request"]["expected_output"])
    assert "Halts at classify" in surface
    assert "plate-owned" in surface
    assert "/age" in surface
    assert "never blending a quality verdict into the completion record" in surface


def test_plate_is_installed_and_routed() -> None:
    assert '"./skills/plate"' in read(".claude-plugin/plugin.json")
    assert "`/plate`" in read("README.md")
    assert "`/plate`" in read("AGENTS.md")
    for path in (
        "skills/cure/SKILL.md",
        "skills/cook/SKILL.md",
        "skills/mold/SKILL.md",
        "skills/affinage/SKILL.md",
        "skills/cook/references/curd-prompt.md",
        "skills/cook/references/wiring-prompt.md",
        "skills/cook/references/pr-planner-prompt.md",
        "skills/cheese/SKILL.md",
        "skills/cheese/references/classification.md",
        "skills/cheese/references/coherence-check.md",
        "skills/cheese/references/handoff-gate.md",
    ):
        body = read(path)
        assert "/commit" not in body
        assert "/pr-stack" not in body


def test_landing_block_answers_the_layout_question() -> None:
    topology = read("skills/plate/references/topology.md")
    fan_pathway = read("skills/cook/references/fan-pathway.md")
    cook_skill = read("skills/cook/SKILL.md")
    flat_topology = " ".join(topology.split())
    assert "`landing` block" in topology
    assert "names the layer and the files in conflict" in flat_topology
    assert "collapse to `single` and state the deviation" in flat_topology
    assert "`easy_cheese_schemas.manifest.plate_layout_for`" in fan_pathway
    assert "`easy_cheese_schemas.manifest.plate_layout_for`" in topology
    assert "`/plate` decides the shape from the curd plan" in fan_pathway
    assert "--spec <spec-path>" in cook_skill
    assert "refused before coder dispatch" in cook_skill
    mini_spec = read("skills/mold/references/mini-spec-mode.md")
    curdle = read("skills/mold/references/curdle.md")
    assert "landing:\n  shape: single | orthogonal_flat | stacked_linear | diamond_stack" in mini_spec
    assert "Mini-spec mode writes `shape: single`" in mini_spec
    assert "landing:\n  shape: single | orthogonal_flat | stacked_linear | diamond_stack" in curdle
    assert "settle landing shape and curd independence before execution" in curdle
    assert '/cook --auto --spec "$SPEC"' in curdle
