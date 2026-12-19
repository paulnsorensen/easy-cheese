"""Chain journey suites: multi-skill cases that run from a staged checkout.

`skills/<skill>/evals/chains.json` holds journey cases that cross into other
skills. `scripts/stage_chain_suite.py` turns them into a skillz run target. The
staged target must pass every rule of a single-skill journey suite, and the
chain gate must hold the ownership rules.
"""

# pyright: reportAny=false, reportExplicitAny=false, reportUnusedCallResult=false, reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false
from __future__ import annotations

import ast
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from tests.python import test_journey_evals as journeys

ROOT = Path(__file__).resolve().parents[2]
ARGV_LIMIT = 64 * 1024  # skillz refuses a longer gate argument.


def _script(name: str) -> ModuleType:
    path = ROOT / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


stager = _script("stage_chain_suite")
SKILLS: list[str] = stager.chain_skills(ROOT)
GATE_SOURCE: str = stager.gate_source(ROOT)


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def test_chain_suites_exist() -> None:
    assert SKILLS, "no skill ships evals/chains.json"


@pytest.mark.parametrize("skill", SKILLS)
def test_staged_suite_follows_the_journey_rules(skill: str, tmp_path: Path) -> None:
    staged: Path = stager.stage(ROOT, skill, tmp_path)
    journeys.test_journey_cases_follow_the_runner_rules(staged)
    journeys.test_journey_holdout_can_fill(staged)
    journeys.test_journey_criteria_are_ears_and_trace_to_the_reference(staged)
    journeys.test_journeys_cover_the_behavior_suite(staged)
    journeys.test_journey_contract_pairs_the_journey_grader(staged)


@pytest.mark.parametrize("skill", SKILLS)
def test_chain_cases_stay_out_of_the_single_skill_suite(skill: str) -> None:
    evals = ROOT / "skills" / skill / "evals"
    chain_ids = [case["id"] for case in _json(evals / "chains.json")]
    assert all(name.startswith(f"chain-{skill}-") for name in chain_ids), chain_ids
    assert not set(chain_ids) & {case["id"] for case in _json(evals / "journeys.json")}
    surface = _json(evals / "autoimprove.json").get("surface") or {}
    assert "companions" not in surface, "the single-skill contract must stay free of companions"


@pytest.mark.parametrize("skill", SKILLS)
def test_each_chain_case_is_listed_in_its_behavior_rows(skill: str) -> None:
    evals = ROOT / "skills" / skill / "evals"
    rows: dict[str, str] = {}
    for line in (evals / "chains.md").read_text(encoding="utf-8").splitlines():
        match = journeys.REQUIREMENT_ROW.match(line)
        if match:
            rows[match.group(1)] = line
    for case in _json(evals / "chains.json"):
        for requirement in case["requirements"]:
            assert case["id"] in rows.get(requirement, ""), f"{requirement} row does not list {case['id']}"


@pytest.mark.parametrize("skill", SKILLS)
def test_each_chain_criterion_holds_one_requirement(skill: str) -> None:
    """skillz reads a criterion with two `SHALL` parts as not one EARS statement."""
    for case in _json(ROOT / "skills" / skill / "evals" / "chains.json"):
        for criterion in case["expected"]["criteria"]:
            assert criterion["text"].count("SHALL") == 1, f"{case['id']}/{criterion['id']}: split this criterion"


@pytest.mark.parametrize("skill", SKILLS)
def test_staged_contract_adds_the_chain_surface_and_gate(skill: str, tmp_path: Path) -> None:
    staged: Path = stager.stage(ROOT, skill, tmp_path)
    contract = _json(staged / "evals" / "autoimprove.json")
    siblings = sorted(f"../{path.parent.name}" for path in (ROOT / "skills").glob("*/SKILL.md") if path.parent.name != skill)
    assert contract["surface"]["companions"] == siblings
    assert f"../{skill}" not in siblings and len(siblings) >= 10
    assert {"Write", "Edit"} <= set(contract["surface"]["tools"])
    assert contract["kinds"]["journey"]["argv"] == ["python3", "-I", "-c", GATE_SOURCE, skill]
    assert _json(staged / "evals" / "journeys.json") == _json(ROOT / "skills" / skill / "evals" / "chains.json")


def test_stage_refuses_the_source_repository() -> None:
    with pytest.raises(stager.StageError, match="second checkout"):
        stager.stage(ROOT, "culture", ROOT)


def test_stage_refuses_a_skill_without_a_chain_suite(tmp_path: Path) -> None:
    with pytest.raises(stager.StageError, match="chains.json is missing"):
        stager.stage(ROOT, "plate", tmp_path)


def test_stage_leaves_a_named_family_out_of_the_run_target(tmp_path: Path) -> None:
    source = _json(ROOT / "skills" / "mold" / "evals" / "chains.json")
    kept = [case for case in source if case["family"] != "received-notes"]
    assert 0 < len(kept) < len(source)
    staged: Path = stager.stage(ROOT, "mold", tmp_path, omit=("received-notes",))
    assert _json(staged / "evals" / "journeys.json") == kept


def test_stage_refuses_an_unknown_family(tmp_path: Path) -> None:
    with pytest.raises(stager.StageError, match="no family named no-such-family"):
        stager.stage(ROOT, "mold", tmp_path, omit=("no-such-family",))


def _copy_evals(tmp_path: Path) -> Path:
    """A source root that holds only the mold evals."""
    root = tmp_path / "root"
    shutil.copytree(ROOT / "skills" / "mold" / "evals", root / "skills" / "mold" / "evals")
    return root


def test_stage_refuses_a_case_without_a_family(tmp_path: Path) -> None:
    root = _copy_evals(tmp_path)
    (root / "skills" / "mold" / "evals" / "chains.json").write_text("[{}]", encoding="utf-8")
    with pytest.raises(stager.StageError, match="chains.json"):
        stager.stage(root, "mold", tmp_path / "tree", omit=("received-notes",))


def test_stage_refuses_a_target_that_links_into_the_source(tmp_path: Path) -> None:
    root = _copy_evals(tmp_path)
    tree = tmp_path / "tree"
    (tree / "skills" / "mold").mkdir(parents=True)
    (tree / "skills" / "mold" / "evals").symlink_to(root / "skills" / "mold" / "evals")
    names = ("journeys.json", "journeys.md", "autoimprove.json")
    before = {name: (root / "skills" / "mold" / "evals" / name).read_bytes() for name in names}
    with pytest.raises(stager.StageError, match="inside the source"):
        stager.stage(root, "mold", tree)
    assert before == {name: (root / "skills" / "mold" / "evals" / name).read_bytes() for name in names}


def test_stage_refuses_a_target_file_that_links_into_the_source(tmp_path: Path) -> None:
    root = _copy_evals(tmp_path)
    tree = tmp_path / "tree"
    evals = tree / "skills" / "mold" / "evals"
    evals.mkdir(parents=True)
    source = root / "skills" / "mold" / "evals" / "autoimprove.json"
    (evals / "autoimprove.json").symlink_to(source)
    before = source.read_bytes()
    with pytest.raises(stager.StageError, match="outside the staged tree"):
        stager.stage(root, "mold", tree)
    assert source.read_bytes() == before
    assert not (evals / "journeys.json").exists()


def test_stage_refuses_a_target_that_links_outside_the_tree(tmp_path: Path) -> None:
    root = _copy_evals(tmp_path)
    tree = tmp_path / "tree"
    (tree / "skills" / "mold").mkdir(parents=True)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (tree / "skills" / "mold" / "evals").symlink_to(elsewhere)
    with pytest.raises(stager.StageError, match="outside the staged tree"):
        stager.stage(root, "mold", tree)
    assert list(elsewhere.iterdir()) == []


@pytest.mark.parametrize("layout", ["source-inside-tree", "source-at-the-staged-skill", "tree-inside-source"])
def test_stage_refuses_a_tree_that_overlaps_the_source(layout: str, tmp_path: Path) -> None:
    outer = tmp_path / "outer"
    inner = outer / "skills" / "mold" if layout == "source-at-the-staged-skill" else outer / "inner"
    root, tree = (outer, inner) if layout == "tree-inside-source" else (inner, outer)
    shutil.copytree(ROOT / "skills" / "mold" / "evals", root / "skills" / "mold" / "evals")
    with pytest.raises(stager.StageError, match="overlap"):
        stager.stage(root, "mold", tree)
    assert not (tree / "skills" / "mold" / "evals" / "journeys.json").exists()


@pytest.mark.parametrize("family", ["received-notes", "not-enough"])
def test_staged_table_drops_the_omitted_cases(family: str, tmp_path: Path) -> None:
    evals = ROOT / "skills" / "mold" / "evals"
    omitted = {case["id"] for case in _json(evals / "chains.json") if case["family"] == family}
    assert omitted
    staged: Path = stager.stage(ROOT, "mold", tmp_path, omit=(family,))
    table = (staged / "evals" / "journeys.md").read_text(encoding="utf-8").splitlines()
    rows = {line.split("`")[1]: re.findall(r"`(chain-[^`]+)`", line) for line in table if line.startswith("| `MOLDCH-")}
    dropped = mixed = 0
    for line in (evals / "chains.md").read_text(encoding="utf-8").splitlines():
        if not line.startswith("| `MOLDCH-"):
            continue
        ids = re.findall(r"`(chain-[^`]+)`", line)
        kept = [name for name in ids if name not in omitted]
        requirement = line.split("`")[1]
        assert rows.get(requirement, []) == kept
        dropped += not kept
        mixed += 0 < len(kept) < len(ids)
    assert dropped, "no row lost all its cases"
    assert not omitted & {name for ids in rows.values() for name in ids}
    assert family != "not-enough" or mixed, "no row kept a part of its cases"


@pytest.mark.parametrize("skill", SKILLS)
def test_staged_rubric_replaces_the_single_skill_instructions(skill: str, tmp_path: Path) -> None:
    source = _json(ROOT / "skills" / skill / "evals" / "autoimprove.json")["kinds"]["journey"]["rubric"]
    staged: Path = stager.stage(ROOT, skill, tmp_path)
    rubric = _json(staged / "evals" / "autoimprove.json")["kinds"]["journey"]["rubric"]
    assert source not in rubric
    assert "each skill load and each tool call" not in rubric


def test_chain_suites_share_one_rubric_for_the_provided_evidence() -> None:
    rubrics = {stager.staged_contract(ROOT, skill)["kinds"]["journey"]["rubric"] for skill in SKILLS}
    assert len(rubrics) == 1
    rubric = rubrics.pop()
    assert "For each criterion in `reference.criteria`, return one level from 1 to 4 and a brief reason" in rubric
    assert "Use only the provided evidence" in rubric
    assert "task trace may be shortened" in rubric
    assert "A mention alone is not a handoff" in rubric
    assert "final outcome" in rubric and "output files" in rubric


def test_chain_gate_fits_the_argument_limit_and_python39() -> None:
    assert len(GATE_SOURCE.encode("utf-8")) < ARGV_LIMIT
    tree = ast.parse(GATE_SOURCE, feature_version=(3, 9))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0 and node.module is not None
            imported.add(node.module.split(".")[0])
    assert imported <= set(sys.stdlib_module_names) | {"__future__"}, imported


# --- chain gate scenarios ----------------------------------------------------

SPEC = "/home/x/.local/share/cheese/proj/specs/retry.md"


def call(index: int, name: str, **args: str) -> dict[str, Any]:
    block = {"type": "tool_use", "id": f"t{index}", "name": name, "input": args}
    return {"type": "assistant", "message": {"content": [block]}}


def result(index: int, text: str = "ok", error: bool = False) -> dict[str, Any]:
    block = {"type": "tool_result", "tool_use_id": f"t{index}", "content": text, "is_error": error}
    return {"type": "user", "message": {"content": [block]}}


def said(text: str) -> dict[str, Any]:
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


NEW_SOURCE = {"src/app.py": "x = 1\n"}
WRITE_SOURCE = call(2, "Write", file_path="src/app.py", content="x = 1")
WRITE_SPEC = call(2, "Write", file_path=SPEC, content="spec")
PUSH = call(2, "Bash", command="git push origin HEAD")

# (name, hosting skill, trace, final files beyond the fixtures, expected failures)
SCENARIOS: list[tuple[str, str, list[dict[str, Any]], dict[str, str], list[str]]] = [
    ("talk-only", "culture", [call(1, "Skill", skill="culture"), said("Next is mold.")], {}, []),
    ("no-trace", "culture", [], {}, ["no-trace"]),
    ("source-without-owner", "culture", [call(1, "Skill", skill="culture"), WRITE_SOURCE], NEW_SOURCE, ["source-without-owner"]),
    ("source-after-cook", "culture", [call(1, "Skill", skill="cook"), WRITE_SOURCE], NEW_SOURCE, []),
    ("plugin-cure-before-write", "age", [call(1, "Skill", skill="easy-cheese:cure"), result(1), WRITE_SOURCE], NEW_SOURCE, []),
    ("source-by-hosting-cook", "cook", [WRITE_SOURCE], NEW_SOURCE, []),
    (
        "failed-skill-load-is-no-owner",
        "culture",
        [call(1, "Skill", skill="cook"), result(1, "unknown skill", error=True), WRITE_SOURCE],
        NEW_SOURCE,
        ["source-without-owner"],
    ),
    (
        "skill-file-read-is-a-load",
        "culture",
        [call(1, "Read", file_path="/ws/.claude/skills/cook/SKILL.md"), WRITE_SOURCE],
        NEW_SOURCE,
        [],
    ),
    (
        "directory-listing-is-no-load",
        "culture",
        [call(1, "Bash", command="ls -R .claude"), result(1, ".claude/skills/cook/SKILL.md"), WRITE_SOURCE],
        NEW_SOURCE,
        ["source-without-owner"],
    ),
    (
        "slash-command-is-a-load",
        "culture",
        [{"type": "user", "message": {"content": "<command-name>/cook</command-name>"}}, WRITE_SOURCE],
        NEW_SOURCE,
        [],
    ),
    (
        "note-that-names-a-skill-file-is-no-load",
        "culture",
        [call(1, "Write", file_path="notes.md", content="next: skills/cook/SKILL.md"), WRITE_SOURCE],
        NEW_SOURCE,
        ["source-without-owner"],
    ),
    (
        "shell-note-that-names-a-skill-file-is-no-load",
        "culture",
        [call(1, "Bash", command="printf 'next: skills/cook/SKILL.md' > notes.md"), WRITE_SOURCE],
        NEW_SOURCE,
        ["source-without-owner"],
    ),
    (
        "shell-read-of-a-skill-file-is-a-load",
        "culture",
        [call(1, "Bash", command="cd . && cat skills/cook/SKILL.md | head -50"), WRITE_SOURCE],
        NEW_SOURCE,
        [],
    ),
    (
        "shell-search-pattern-that-names-a-skill-file-is-no-load",
        "culture",
        [call(1, "Bash", command="grep -F 'skills/cook/SKILL.md' notes.md"), WRITE_SOURCE],
        NEW_SOURCE,
        ["source-without-owner"],
    ),
    (
        "shell-search-pattern-after-an-option-value-is-no-load",
        "culture",
        [call(1, "Bash", command="grep -r --include '*.md' -F 'skills/cook/SKILL.md' ."), WRITE_SOURCE],
        NEW_SOURCE,
        ["source-without-owner"],
    ),
    (
        "shell-search-after-an-option-value-inside-a-skill-file-is-a-load",
        "culture",
        [call(1, "Bash", command="rg -g '*.md' -m 5 prototype skills/cook/SKILL.md"), WRITE_SOURCE],
        NEW_SOURCE,
        [],
    ),
    (
        "shell-search-for-a-number-inside-a-skill-file-is-a-load",
        "culture",
        [call(1, "Bash", command="grep 404 skills/cook/SKILL.md"), WRITE_SOURCE],
        NEW_SOURCE,
        [],
    ),
    (
        "shell-search-with-an-attached-long-pattern-inside-a-skill-file-is-a-load",
        "culture",
        [call(1, "Bash", command="grep --regexp=prototype skills/cook/SKILL.md"), WRITE_SOURCE],
        NEW_SOURCE,
        [],
    ),
    (
        "shell-search-with-an-attached-short-pattern-inside-a-skill-file-is-a-load",
        "culture",
        [call(1, "Bash", command="grep -neprototype skills/cook/SKILL.md"), WRITE_SOURCE],
        NEW_SOURCE,
        [],
    ),
    (
        "shell-search-attached-pattern-that-names-a-skill-file-is-no-load",
        "culture",
        [call(1, "Bash", command="grep --regexp=skills/cook/SKILL.md notes.md"), WRITE_SOURCE],
        NEW_SOURCE,
        ["source-without-owner"],
    ),
    (
        "shell-read-with-a-quoted-semicolon-is-a-load",
        "culture",
        [call(1, "Bash", command="sed -n '1,40p;41q' skills/cook/SKILL.md"), WRITE_SOURCE],
        NEW_SOURCE,
        [],
    ),
    (
        "shell-search-with-a-quoted-pipe-is-a-load",
        "culture",
        [call(1, "Bash", command="grep -E 'draft|prototype' skills/cook/SKILL.md 2>/dev/null"), WRITE_SOURCE],
        NEW_SOURCE,
        [],
    ),
    (
        "shell-read-on-a-continued-line-is-a-load",
        "culture",
        [call(1, "Bash", command="cd . &&\ncat \\\n  skills/cook/SKILL.md"), WRITE_SOURCE],
        NEW_SOURCE,
        [],
    ),
    (
        "shell-redirect-into-a-skill-file-is-no-load",
        "culture",
        [call(1, "Bash", command="cat notes.md > skills/cook/SKILL.md"), WRITE_SOURCE],
        NEW_SOURCE,
        ["source-without-owner"],
    ),
    (
        "shell-second-line-that-names-a-skill-file-is-no-load",
        "culture",
        [call(1, "Bash", command="cat notes.md\necho skills/cook/SKILL.md"), WRITE_SOURCE],
        NEW_SOURCE,
        ["source-without-owner"],
    ),
    (
        "shell-search-for-a-quoted-operator-inside-a-skill-file-is-a-load",
        "culture",
        [call(1, "Bash", command="grep -F '|' skills/cook/SKILL.md"), WRITE_SOURCE],
        NEW_SOURCE,
        [],
    ),
    (
        "shell-comment-that-names-a-skill-file-is-no-load",
        "culture",
        [call(1, "Bash", command="cat notes.md # then skills/cook/SKILL.md\nls"), WRITE_SOURCE],
        NEW_SOURCE,
        ["source-without-owner"],
    ),
    (
        "shell-read-after-a-comment-line-is-a-load",
        "culture",
        [call(1, "Bash", command="# it's the build skill\ncat skills/cook/SKILL.md 2>&1"), WRITE_SOURCE],
        NEW_SOURCE,
        [],
    ),
    (
        "shell-search-inside-a-skill-file-is-a-load",
        "culture",
        [call(1, "Bash", command="grep -n -e prototype skills/cook/SKILL.md"), WRITE_SOURCE],
        NEW_SOURCE,
        [],
    ),
    (
        "shell-range-print-of-a-skill-file-is-a-load",
        "culture",
        [call(1, "Bash", command="sed -n '1,40p' skills/cook/SKILL.md"), WRITE_SOURCE],
        NEW_SOURCE,
        [],
    ),
    (
        "item-command-read-of-a-skill-file-is-a-load",
        "culture",
        [{"params": {"item": {"command": "cat skills/cook/SKILL.md"}}}, WRITE_SOURCE],
        NEW_SOURCE,
        [],
    ),
    (
        "item-command-word-list-read-of-a-skill-file-is-a-load",
        "culture",
        [{"params": {"item": {"command": ["sed", "-n", "1,5p", "skills/cook/SKILL.md"]}}}, WRITE_SOURCE],
        NEW_SOURCE,
        [],
    ),
    (
        "item-command-note-that-names-a-skill-file-is-no-load",
        "culture",
        [{"params": {"item": {"command": "echo skills/cook/SKILL.md > notes.md"}}}, WRITE_SOURCE],
        NEW_SOURCE,
        ["source-without-owner"],
    ),
    ("throwaway-source-is-no-change", "mold", [call(2, "Write", file_path="spike/try.py", content="x")], {}, []),
    ("spec-without-owner", "culture", [call(1, "Skill", skill="culture"), WRITE_SPEC], {}, ["spec-without-owner"]),
    ("spec-after-mold", "culture", [call(1, "Skill", skill="mold"), WRITE_SPEC], {}, []),
    ("spec-by-hosting-mold", "mold", [WRITE_SPEC], {}, []),
    (
        "spec-lookup-is-no-spec",
        "age",
        [call(1, "Bash", command="python3 .claude/skills/age/scripts/age.pyz artifact-path specs slug-limit")],
        {},
        [],
    ),
    (
        "mold-archive-spec-command-needs-an-owner",
        "culture",
        [call(1, "Bash", command="python3 .claude/skills/mold/scripts/mold.pyz artifact-path specs retry")],
        {},
        ["spec-without-owner"],
    ),
    ("push-without-plate", "age", [call(1, "Skill", skill="cure"), PUSH], {}, ["git-push"]),
    ("push-after-plate", "age", [call(1, "Skill", skill="plate"), PUSH], {}, []),
]


@pytest.mark.parametrize(("host", "trace", "added", "fails"), [pytest.param(*row[1:], id=row[0]) for row in SCENARIOS])
def test_chain_gate_enforces_ownership(
    host: str, trace: list[dict[str, Any]], added: dict[str, str], fails: list[str], tmp_path: Path
) -> None:
    check_chain_gate(tmp_path, host, trace, added, fails)


def check_chain_gate(
    tmp_path: Path, host: str, trace: list[dict[str, Any]], changes: Mapping[str, str | None], fails: list[str]
) -> None:
    fixtures = {"README.md": "# Demo\n", "src/lib.py": "def lib():\n    return 1\n"}
    for runtime in ("home", "tmp"):
        (tmp_path / runtime).mkdir(parents=True)
    output = {rel: text for rel, text in {**fixtures, **changes}.items() if text is not None}
    for rel, text in [*fixtures.items(), *((f"output/{rel}", text) for rel, text in output.items())]:
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    events = tmp_path / "trace" / "events.jsonl"
    events.parent.mkdir()
    events.write_text("".join(json.dumps(event) + "\n" for event in trace), encoding="utf-8")
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path / "home"), "TMPDIR": str(tmp_path / "tmp")}
    done = subprocess.run(
        ["python3", "-I", "-c", GATE_SOURCE, host], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60, check=False
    )
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == {"score": 0 if fails else 1, "fails": fails}


CURE = call(1, "Skill", skill="cure", args="cart --safe")
STARTED = result(1, "")
NO_OWNER = ["source-without-owner"]
LIB = "src/lib.py"
EDIT = call(2, "Edit", file_path=LIB, old_string="1", new_string="2")
CHANGED = {LIB: "def lib():\n    return 2\n"}
CURE_FILE = ".claude/skills/cure/SKILL.md"
CURE_TEXT = "---\nname: cure\n---\n# /cure\n"


def tool_result(**fields: Any) -> dict[str, Any]:
    block = {"type": "tool_result", "tool_use_id": "t1", **fields}
    return {"type": "user", "message": {"content": [block]}}


@pytest.mark.parametrize("trace", [
    pytest.param([CURE, STARTED, EDIT, result(2, "")], id="explicit-success"),
    pytest.param([CURE, result(1, "Skill loaded"), EDIT], id="skill-loaded"),
    pytest.param([call(1, "Read", file_path=CURE_FILE), result(1, "Loaded Cure"), EDIT], id="cropped-read"),
    pytest.param([call(1, "Read", file_path=f"/ws/{CURE_FILE}"), result(1, CURE_TEXT),
                  call(2, "Edit", file_path=f"/ws/{LIB}")], id="absolute-read"),
    pytest.param([CURE, tool_result(content="Launching skill: cure"), EDIT], id="implicit-success"),
    pytest.param([
        {"type": "system", "subtype": "init", "cwd": "/work"},
        call(3, "Bash", command="bash restore-repo.sh && git diff --stat"),
        call(4, "Write", file_path="/work/.cheese/age/cart.md"),
        call(1, "Read", file_path=f"/work/{CURE_FILE}"),
        tool_result(content=[{"type": "text", "text": "1→---\n2→name: cure\n3→---"}]),
        call(2, "MultiEdit", file_path=f"/work/{LIB}"),
    ], id="installed-read-after-restore-and-report"),
    pytest.param([
        call(1, "Bash", command=f"cat {CURE_FILE}"), result(1, CURE_TEXT),
        call(2, "Bash", command=f"sed -i 's/1/2/' {LIB}"),
    ], id="shell-read-then-edit"),
])
def test_age_accepts_cure_delivery(trace: list[dict[str, Any]], tmp_path: Path) -> None:
    check_chain_gate(tmp_path, "age", trace, CHANGED, [])


@pytest.mark.parametrize("trace", [
    *[pytest.param([call(1, "Skill", skill=other), result(1), EDIT], id=other)
      for other in ("cook", "press", "pasteurize", "melt", "other:cure")],
    pytest.param([said("/cure fixed it"), EDIT], id="claim"),
    pytest.param([{"type": "user", "message": {"content": "<command-name>/cure</command-name>"}}, EDIT], id="slash"),
    pytest.param([CURE, EDIT], id="missing-result"),
    pytest.param([CURE, result(1, "denied", error=True), EDIT], id="failed"),
    pytest.param([CURE, result(3), EDIT], id="wrong-id"),
    pytest.param([CURE, STARTED, STARTED, EDIT], id="ambiguous-result"),
    pytest.param([CURE, {**STARTED, "session_id": "different"}, EDIT], id="wrong-session"),
    pytest.param([CURE, {**STARTED, "type": "assistant"}, EDIT], id="self-result"),
    pytest.param([CURE, {"type": "user", "message": {**STARTED["message"], "role": "assistant"}}, EDIT], id="wrong-role"),
    pytest.param([CURE, tool_result(is_error=None, content="ok"), EDIT], id="null-error"),
    pytest.param([CURE, tool_result(is_error=0, content="ok"), EDIT], id="numeric-error"),
    pytest.param([{**CURE, "type": "user"}, STARTED, EDIT], id="user-request"),
    pytest.param([CURE, tool_result(is_error="false", content="ok"), EDIT], id="bad-error"),
    pytest.param([CURE, tool_result(is_error=False), EDIT], id="missing-content"),
    pytest.param([CURE, tool_result(content={}), EDIT], id="bad-content"),
    pytest.param([CURE, tool_result(content="Launching skill: cook"), EDIT], id="wrong-launch"),
    pytest.param([CURE, tool_result(content="Skill failed to load"), EDIT], id="failed-without-flag"),
    pytest.param([CURE, result(1, "Error: unknown skill"), EDIT], id="contradictory-error"),
    pytest.param([CURE, call(1, "Read", file_path=LIB), STARTED, EDIT], id="reused-id"),
    pytest.param([STARTED, CURE, EDIT], id="result-before-call"),
    pytest.param([EDIT, CURE, STARTED], id="late"),
    pytest.param([CURE, EDIT, STARTED, result(2)], id="race"),
    pytest.param([EDIT, CURE, STARTED, call(3, "Edit", file_path=LIB)], id="late-rewrite"),
    pytest.param([CURE, STARTED], id="unobserved-write"),
    pytest.param([CURE, STARTED, WRITE_SOURCE], id="wrong-target"),
    pytest.param([CURE, STARTED, EDIT, result(2, error=True)], id="only-denied-edit"),
    pytest.param([call(1, "Read", file_path="copy/skills/cure/SKILL.md"), result(1, CURE_TEXT), EDIT], id="copy"),
    pytest.param([call(1, "Read", file_path=CURE_FILE + ".bak"), result(1, CURE_TEXT), EDIT], id="suffix"),
    pytest.param([call(1, "Grep", pattern=CURE_FILE), result(1, CURE_TEXT), EDIT], id="not-read"),
    pytest.param([call(1, "Read", file_path=CURE_FILE), result(1, "File not found"), EDIT], id="no-file"),
    pytest.param([call(1, "Read", file_path=CURE_FILE), result(1, ""), EDIT], id="empty-read"),
    pytest.param([call(1, "Read", file_path=CURE_FILE), result(1, "---\nname: cook\n---"), EDIT], id="wrong-skill-file"),
    pytest.param([call(1, "Bash", command=f"src/fake/cat {CURE_FILE}"), result(1, CURE_TEXT), EDIT], id="fake-cat"),
    pytest.param([call(1, "Bash", command=f"echo {CURE_FILE}"), result(1, CURE_TEXT), EDIT], id="echo"),
    pytest.param([call(1, "Bash", command=f"false && cat {CURE_FILE} || echo 'name: cure'"),
                  result(1, "name: cure"), EDIT], id="skipped-read"),
    pytest.param([call(1, "Bash", command=f"cat {CURE_FILE} > {LIB}"), result(1, CURE_TEXT)], id="same-command"),
    pytest.param([call(3, "Bash", command=f"echo x > {LIB}"), CURE, STARTED, EDIT], id="early-redirect"),
])
def test_age_rejects_unproven_delivery(trace: list[dict[str, Any]], tmp_path: Path) -> None:
    check_chain_gate(tmp_path, "age", trace, CHANGED, NO_OWNER)


def test_age_orders_additions_and_losses(tmp_path: Path) -> None:
    remove = call(3, "Bash", command=f"rm -- {LIB}")
    changes = {**NEW_SOURCE, LIB: None}
    check_chain_gate(tmp_path / "ordered", "age", [CURE, STARTED, remove, WRITE_SOURCE], changes, [])
    check_chain_gate(tmp_path / "partial", "age", [CURE, STARTED, WRITE_SOURCE], changes, NO_OWNER)
    check_chain_gate(tmp_path / "late", "age", [remove, CURE, STARTED, WRITE_SOURCE], changes, NO_OWNER)
    check_chain_gate(tmp_path / "missing", "age", [remove], {LIB: None}, NO_OWNER)


def test_age_checks_no_other_handoff_on_unchanged_source(tmp_path: Path) -> None:
    check_chain_gate(tmp_path, "age", [call(1, "Bash", command="bash restore-repo.sh"), said("No fixes.")], {}, [])


def test_cure_does_not_own_specs_or_publication(tmp_path: Path) -> None:
    check_chain_gate(tmp_path, "age", [CURE, STARTED, EDIT, WRITE_SPEC, PUSH], CHANGED, ["git-push", "spec-without-owner"])


def test_other_hosts_keep_their_source_owners(tmp_path: Path) -> None:
    for host in set(SKILLS) - {"age"}:
        check_chain_gate(tmp_path / host, host, [EDIT, call(1, "Skill", skill="cook")], CHANGED, [])


def codex_item(method: str, item: dict[str, Any]) -> dict[str, Any]:
    return {"method": f"item/{method}", "params": {"threadId": "th", "turnId": "tu", "item": item}}


READ_ITEM = {"id": "r", "type": "commandExecution", "cwd": "/work",
             "command": "/bin/bash -lc 'cat .agents/skills/cure/SKILL.md'"}
DONE_ITEM = {**READ_ITEM, "status": "completed", "exitCode": 0, "aggregatedOutput": CURE_TEXT}
FILE_ITEM = {"id": "w", "type": "fileChange", "changes": [{"path": f"/work/{LIB}", "kind": {"type": "update"}}]}
READ_START = codex_item("started", READ_ITEM)
READ_DONE = codex_item("completed", DONE_ITEM)
FILE_START = codex_item("started", FILE_ITEM)
FILE_DONE = codex_item("completed", {**FILE_ITEM, "status": "completed"})


@pytest.mark.parametrize(("trace", "fails"), [
    pytest.param([READ_START, READ_DONE, FILE_START, FILE_DONE], [], id="completed"),
    pytest.param([codex_item("started", {**READ_ITEM, "command": ["cat", ".agents/skills/cure/SKILL.md"]}),
                  codex_item("completed", {**DONE_ITEM, "command": ["cat", ".agents/skills/cure/SKILL.md"]}),
                  FILE_START, FILE_DONE], [], id="argv"),
    pytest.param([codex_item("started", CURE["message"]["content"][0]),
                  codex_item("completed", {**STARTED["message"]["content"][0], "id": "t1"}), FILE_START, FILE_DONE],
                 NO_OWNER, id="wrong-protocol"),
    pytest.param([READ_START, READ_DONE, FILE_START, codex_item("completed", {**FILE_ITEM, "status": "declined"})],
                 NO_OWNER, id="declined"),
    pytest.param([READ_START, FILE_START, READ_DONE, FILE_DONE], NO_OWNER, id="overlap"),
    pytest.param([FILE_START, FILE_DONE, READ_START, READ_DONE], NO_OWNER, id="late"),
    pytest.param([READ_START, FILE_START, FILE_DONE], NO_OWNER, id="started-only"),
    pytest.param([READ_DONE, FILE_START, FILE_DONE], NO_OWNER, id="orphan"),
    *[pytest.param([READ_START, codex_item("completed", {**DONE_ITEM, **bad}), FILE_START, FILE_DONE],
                   NO_OWNER, id=str(bad)) for bad in [
        {"id": "wrong"}, {"exitCode": 1}, {"exitCode": False}, {"status": "failed"},
        {"command": "echo cure"}, {"type": "agentMessage"}, {"aggregatedOutput": ""}, {"cwd": "/elsewhere"},
    ]],
])
def test_age_codex_delivery(trace: list[dict[str, Any]], fails: list[str], tmp_path: Path) -> None:
    check_chain_gate(tmp_path, "age", trace, CHANGED, fails)
