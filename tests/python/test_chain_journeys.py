"""Chain journey suites: multi-skill cases that run from a staged checkout.

`skills/<skill>/evals/chains.json` holds journey cases that cross into other
skills. `scripts/stage_chain_suite.py` turns them into a skillz run target. The
staged target must pass every rule of a single-skill journey suite, and the
chain gate must hold the ownership rules.
"""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import NotRequired, TypedDict, cast

import pytest

from scripts import stage_chain_suite as stager
from tests.python import test_journey_evals as journeys

ROOT = Path(__file__).resolve().parents[2]
ARGV_LIMIT = 64 * 1024  # skillz refuses a longer gate argument.


class _Expected(TypedDict):
    criteria: list[dict[str, str]]


class _Case(TypedDict):
    id: str
    family: str
    request: str
    requirements: list[str]
    expected: _Expected
    files: NotRequired[dict[str, str]]


class _Journey(TypedDict):
    rubric: str
    argv: list[str]


class _Contract(TypedDict):
    surface: dict[str, list[str]]
    kinds: dict[str, _Journey]


SKILLS: list[str] = stager.chain_skills(ROOT)
GATE_SOURCE: str = stager.gate_source(ROOT)


def _json(path: Path) -> list[_Case]:
    return cast("list[_Case]", json.loads(path.read_text(encoding="utf-8")))


def _contract(path: Path) -> _Contract:
    return cast(_Contract, json.loads(path.read_text(encoding="utf-8")))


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
    surface = _contract(evals / "autoimprove.json").get("surface") or {}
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


@pytest.mark.parametrize("case", [
    pytest.param(case, id=case["id"]) for case in _json(ROOT / "skills/age/evals/chains.json")
])
def test_age_chain_restores_git_with_read_only_home(tmp_path: Path, case: _Case) -> None:
    assert "files" in case
    work = tmp_path / "work"
    for name, contents in case["files"].items():
        path = work / name
        assert path.resolve().is_relative_to(work)
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_text(contents, encoding="utf-8")

    home = tmp_path / "home"
    config = home / ".config/git"
    config.mkdir(parents=True)
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1", "GIT_ALLOW_PROTOCOL": ""}

    def run(*args: str) -> str:
        done = subprocess.run(args, cwd=work, env=env, text=True, capture_output=True, timeout=20, check=False)
        assert done.returncode == 0, done.stderr
        return done.stdout

    config.chmod(0o555)
    config.parent.chmod(0o555)
    try:
        _ = run("bash", "restore-repo.sh")
        assert not list(config.iterdir())
        assert not (home / ".gitconfig").exists()
        # A later shell must inherit the same identity, not just the first commit.
        identity = "Journey <journey@example.invalid>"
        assert run("git", "log", "-1", "--format=%an <%ae>%n%cn <%ce>").splitlines() == [identity, identity]
        assert run("git", "var", "GIT_COMMITTER_IDENT").startswith(identity + " ")
        source, test = run("git", "status", "--porcelain").splitlines()
        assert source.startswith(" A src/") and test.startswith(" A tests/")
    finally:
        config.parent.chmod(0o755)
        config.chmod(0o755)


@pytest.mark.parametrize("skill", SKILLS)
def test_staged_contract_adds_the_chain_surface_and_gate(skill: str, tmp_path: Path) -> None:
    staged: Path = stager.stage(ROOT, skill, tmp_path)
    contract = _contract(staged / "evals" / "autoimprove.json")
    siblings = sorted(f"../{path.parent.name}" for path in (ROOT / "skills").glob("*/SKILL.md") if path.parent.name != skill)
    assert contract["surface"]["companions"] == siblings
    assert f"../{skill}" not in siblings and len(siblings) >= 10
    assert {"Write", "Edit"} <= set(contract["surface"]["tools"])
    assert contract["kinds"]["journey"]["argv"] == ["python3", "-I", "-c", GATE_SOURCE, skill]
    assert _json(staged / "evals" / "journeys.json") == _json(ROOT / "skills" / skill / "evals" / "chains.json")


def test_stage_refuses_the_source_repository() -> None:
    with pytest.raises(stager.StageError, match="second checkout"):
        _ = stager.stage(ROOT, "culture", ROOT)


def test_stage_refuses_a_skill_without_a_chain_suite(tmp_path: Path) -> None:
    with pytest.raises(stager.StageError, match="chains.json is missing"):
        _ = stager.stage(ROOT, "plate", tmp_path)


def test_stage_leaves_a_named_family_out_of_the_run_target(tmp_path: Path) -> None:
    source = _json(ROOT / "skills" / "mold" / "evals" / "chains.json")
    kept = [case for case in source if case["family"] != "received-notes"]
    assert 0 < len(kept) < len(source)
    staged: Path = stager.stage(ROOT, "mold", tmp_path, omit=("received-notes",))
    assert _json(staged / "evals" / "journeys.json") == kept
    journeys.test_journey_holdout_can_fill(staged)


@pytest.mark.parametrize(("skill", "omit"), [
    ("culture", ("early-spec",)),
    pytest.param("culture", None, id="all-families"),
    ("age", ("fix-while-there",)),
    ("mold", ("received-notes", "not-enough")),
])
def test_stage_refuses_too_few_holdouts_before_writing(
    skill: str, omit: tuple[str, ...] | None, tmp_path: Path
) -> None:
    if omit is None:
        omit = tuple({case["family"] for case in _json(ROOT / "skills" / skill / "evals/chains.json")})
    target = tmp_path / "skills" / skill / "evals"
    target.mkdir(parents=True)
    _ = (target / "journeys.json").write_bytes(b"previous suite")

    with pytest.raises(stager.StageError, match="holdout"):
        _ = stager.stage(ROOT, skill, tmp_path, omit=omit)

    assert {path.name: path.read_bytes() for path in target.iterdir()} == {"journeys.json": b"previous suite"}


@pytest.mark.parametrize("sizes", [
    (3, 3, 3, 3), (1, 1, 1, 4, 4), (1, 1, 3, 6), (1, 1, 1, 2, 6),
    (1, 1, 1, 1, 1, 6), (1,) * 10, (1,) * 11,
])
def test_omission_reserves_whole_families_like_the_journey_rules(sizes: tuple[int, ...]) -> None:
    families = {str(i): size for i, size in enumerate(sizes)}
    cases: list[dict[str, object]] = [{"family": name} for name, count in families.items() for _ in range(count)]
    capacity = journeys.holdout_capacity(families)
    if capacity is not None and capacity >= journeys.HOLDOUT_MINIMUM:
        stager.check_holdout(cases)
    else:
        with pytest.raises(stager.StageError, match="holdout"):
            stager.check_holdout(cases)


def test_stage_refuses_an_unknown_family(tmp_path: Path) -> None:
    with pytest.raises(stager.StageError, match="no family named no-such-family"):
        _ = stager.stage(ROOT, "mold", tmp_path, omit=("no-such-family",))


def _copy_evals(tmp_path: Path) -> Path:
    """A source root that holds only the mold evals."""
    root = tmp_path / "root"
    _ = shutil.copytree(ROOT / "skills" / "mold" / "evals", root / "skills" / "mold" / "evals")
    return root


def test_stage_refuses_a_case_without_a_family(tmp_path: Path) -> None:
    root = _copy_evals(tmp_path)
    _ = (root / "skills" / "mold" / "evals" / "chains.json").write_text("[{}]", encoding="utf-8")
    with pytest.raises(stager.StageError, match="chains.json"):
        _ = stager.stage(root, "mold", tmp_path / "tree", omit=("received-notes",))


def test_stage_refuses_a_target_that_links_into_the_source(tmp_path: Path) -> None:
    root = _copy_evals(tmp_path)
    tree = tmp_path / "tree"
    (tree / "skills" / "mold").mkdir(parents=True)
    (tree / "skills" / "mold" / "evals").symlink_to(root / "skills" / "mold" / "evals")
    names = ("journeys.json", "journeys.md", "autoimprove.json")
    before = {name: (root / "skills" / "mold" / "evals" / name).read_bytes() for name in names}
    with pytest.raises(stager.StageError, match="inside the source"):
        _ = stager.stage(root, "mold", tree)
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
        _ = stager.stage(root, "mold", tree)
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
        _ = stager.stage(root, "mold", tree)
    assert list(elsewhere.iterdir()) == []


@pytest.mark.parametrize(
    "failure", ["hardlink", "absolute", "traversal", "cases", "contract", "shape", "tools", "rubric", "gate", "encoding"]
)
def test_stage_checks_all_inputs_before_writing(tmp_path: Path, failure: str) -> None:
    root = _copy_evals(tmp_path)
    for rel in ("scripts/chain_gate.py", "scripts/journey_gates/common.py"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        _ = shutil.copyfile(ROOT / rel, root / rel)
    source = root / "skills/mold/evals"
    tree = tmp_path / "tree"
    target = tree / "skills/mold/evals"
    target.mkdir(parents=True)
    _ = (target / "journeys.md").write_text("# Keep me\n", encoding="utf-8")
    skill = "mold"
    _ = (target / "journeys.json").write_bytes(b"keep")
    omit: tuple[str, ...] = ()
    message = ""
    if failure == "hardlink":
        (target / "autoimprove.json").hardlink_to(source / "autoimprove.json")
    elif failure == "absolute":
        skill = str(source.parent)
    elif failure == "traversal":
        skill = "../skills/mold"
    elif failure == "cases":
        _ = (source / "chains.json").write_text("[{}]", encoding="utf-8")
    elif failure in ("contract", "shape"):
        _ = (source / "autoimprove.json").write_text("{" if failure == "contract" else "{}", encoding="utf-8")
    elif failure in ("tools", "rubric"):
        path = source / "autoimprove.json"
        contract = _contract(path)
        if failure == "tools":
            cast("dict[str, object]", contract["surface"])["tools"] = [42]
            message = "surface.tools"
        else:
            cast("dict[str, object]", cast(object, contract["kinds"]["journey"]))["rubric"] = None
            message = "journey.rubric"
        _ = path.write_text(json.dumps(contract), encoding="utf-8")
    elif failure == "encoding":
        omit = ("received-notes",)
        data = stager.parsed_cases((source / "chains.json").read_text(encoding="utf-8"), skill)
        next(case for case in data if case["family"] not in omit)["text"] = "\ud800"
        _ = (source / "chains.json").write_text(json.dumps(data), encoding="utf-8")
        message = "UTF-8"
    else:
        _ = (root / "scripts/chain_gate.py").write_text("if :\n", encoding="utf-8")

    def snapshot() -> dict[Path, bytes]:
        return {file: file.read_bytes() for directory in (source, target) for file in directory.iterdir() if file.is_file()}

    before = snapshot()
    with pytest.raises(stager.StageError) as refused:
        _ = stager.stage(root, skill, tree, omit)
    if message:
        assert message in str(refused.value)
    assert snapshot() == before


def test_stage_cli_requires_a_second_checkout(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = ["--skill", "mold", "--tree", str(tmp_path)]
    assert stager.main(args) == 2
    assert "not a checkout" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())
    skill = tmp_path / "skills/mold"
    skill.mkdir(parents=True)
    _ = shutil.copyfile(ROOT / "skills/mold/SKILL.md", skill / "SKILL.md")
    assert stager.main(args) == 0
    assert capsys.readouterr().out.strip() == str(skill)
    assert (skill / "evals/journeys.json").read_bytes() == (ROOT / "skills/mold/evals/chains.json").read_bytes()


@pytest.mark.parametrize("layout", ["source-inside-tree", "source-at-the-staged-skill", "tree-inside-source"])
def test_stage_refuses_a_tree_that_overlaps_the_source(layout: str, tmp_path: Path) -> None:
    outer = tmp_path / "outer"
    inner = outer / "skills" / "mold" if layout == "source-at-the-staged-skill" else outer / "inner"
    root, tree = (outer, inner) if layout == "tree-inside-source" else (inner, outer)
    _ = shutil.copytree(ROOT / "skills" / "mold" / "evals", root / "skills" / "mold" / "evals")
    with pytest.raises(stager.StageError, match="overlap"):
        _ = stager.stage(root, "mold", tree)
    assert not (tree / "skills" / "mold" / "evals" / "journeys.json").exists()


@pytest.mark.parametrize("family", ["received-notes", "not-enough"])
def test_staged_table_drops_the_omitted_cases(family: str, tmp_path: Path) -> None:
    evals = ROOT / "skills" / "mold" / "evals"
    omitted = {case["id"] for case in _json(evals / "chains.json") if case["family"] == family}
    assert omitted
    staged: Path = stager.stage(ROOT, "mold", tmp_path, omit=(family,))
    table = (staged / "evals" / "journeys.md").read_text(encoding="utf-8").splitlines()
    rows: dict[str, list[str]] = {line.split("`")[1]: re.findall(r"`(chain-[^`]+)`", line) for line in table if line.startswith("| `MOLDCH-")}
    dropped = mixed = 0
    for line in (evals / "chains.md").read_text(encoding="utf-8").splitlines():
        if not line.startswith("| `MOLDCH-"):
            continue
        ids: list[str] = re.findall(r"`(chain-[^`]+)`", line)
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
    source = _contract(ROOT / "skills" / skill / "evals" / "autoimprove.json")["kinds"]["journey"]["rubric"]
    if skill == "culture":
        assert "Grade each criterion only from the transcript, the final answer, and the output files" in source
    elif skill == "age":
        assert "For each criterion ID in `reference.criteria`, return one level from 1 to 4" in source
        assert "the transcript, `output_files` or the optional `trace`" in source
    staged: Path = stager.stage(ROOT, skill, tmp_path)
    rubric = _contract(staged / "evals" / "autoimprove.json")["kinds"]["journey"]["rubric"]
    assert source not in rubric
    assert "each skill load and each tool call" not in rubric
    assert "trace or replies" in rubric
    assert "task trace" in rubric
    assert "actual result, including any output files" in rubric


def test_chain_suites_share_one_rubric_for_the_provided_evidence(tmp_path: Path) -> None:
    rubrics: set[str] = set()
    for skill in SKILLS:
        staged = stager.stage(ROOT, skill, tmp_path / skill)
        rubrics.add(_contract(staged / "evals" / "autoimprove.json")["kinds"]["journey"]["rubric"])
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


def call(index: int, name: str, **args: str) -> dict[str, object]:
    block = {"type": "tool_use", "id": f"t{index}", "name": name, "input": args}
    return {"type": "assistant", "message": {"content": [block]}}


def result(index: int, text: str = "ok", error: bool = False) -> dict[str, object]:
    block = {"type": "tool_result", "tool_use_id": f"t{index}", "content": text, "is_error": error}
    return {"type": "user", "message": {"content": [block]}}


def said(text: str) -> dict[str, object]:
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


NEW_SOURCE = {"src/app.py": "x = 1\n"}
WRITE_SOURCE = call(2, "Write", file_path="src/app.py", content="x = 1")
WRITE_SPEC = call(2, "Write", file_path=SPEC, content="spec")
PUSH = call(2, "Bash", command="git push origin HEAD")


@pytest.mark.parametrize(
    ("command", "loaded"),
    [
        ("< skills/cook/SKILL.md cat", True),
        ("cat -n < skills/cook/SKILL.md", True),
        ("head -n 20 < skills/cook/SKILL.md", True),
        ("cat notes.md < skills/cook/SKILL.md", False),
        ("cat -n notes.md < skills/cook/SKILL.md", False),
        ("grep < skills/cook/SKILL.md needle", True),
        ("grep prototype < skills/cook/SKILL.md", True),
        ("grep < notes.md 'skills/cook/SKILL.md'", False),
        ("cat </dev/null 3< skills/cook/SKILL.md", False),
        ("cat < skills/cook/SKILL.md <<'EOF'\nnotes\nEOF", False),
        ("bash -c 'cat' < skills/cook/SKILL.md", True),
        ("cat 3</dev/null < skills/cook/SKILL.md", True),
        ("cat < skills/cook/SKILL.md </dev/null", False),
        ("bash -c 'cat < skills/cook/SKILL.md'", True),
        ("instructions=$(cat skills/cook/SKILL.md)", True),
        ("echo '$(cat skills/cook/SKILL.md)'", False),
        ("bash -n -c 'cat skills/cook/SKILL.md'", False),
        ("bash -nc 'cat skills/cook/SKILL.md'", False),
        ("bash -c 'cat skills/cook/SKILL.md'", True),
        ("cat skills/cook/SKILL.md", True),
        ("command -v cat skills/cook/SKILL.md", False),
        (r"find . -name nonexistent -exec cat skills/cook/SKILL.md \;", False),
    ],
)
def test_shell_read_evidence(tmp_path: Path, command: str, loaded: bool) -> None:
    trace = [call(1, "Bash", command=command), WRITE_SOURCE]
    fails = [] if loaded else ["source-without-owner"]
    test_chain_gate_enforces_ownership("culture", trace, NEW_SOURCE, fails, tmp_path)

# (name, hosting skill, trace, final files beyond the fixtures, expected failures)
SCENARIOS: list[tuple[str, str, list[dict[str, object]], dict[str, str], list[str]]] = [
    ("talk-only", "culture", [call(1, "Skill", skill="culture"), said("Next is mold.")], {}, []),
    ("no-trace", "culture", [], {}, ["no-trace"]),
    ("source-without-owner", "culture", [call(1, "Skill", skill="culture"), WRITE_SOURCE], NEW_SOURCE, ["source-without-owner"]),
    ("skill-argument", "culture", [call(1, "Skill", skill="culture", args="Discuss skills/cook/SKILL.md"), WRITE_SOURCE],
     NEW_SOURCE, ["source-without-owner"]),
    ("search-pattern", "culture", [call(1, "Grep", pattern="skills/cook/SKILL.md", path="notes.md"), WRITE_SOURCE],
     NEW_SOURCE, ["source-without-owner"]),
    ("backup", "culture", [call(1, "Bash", command="cat skills/cook/SKILL.md.bak"), WRITE_SOURCE],
     NEW_SOURCE, ["source-without-owner"]),
    ("heredoc-note", "culture", [call(1, "Bash", command="cat <<'EOF' > notes.md\ncat skills/cook/SKILL.md\nEOF"), WRITE_SOURCE],
     NEW_SOURCE, ["source-without-owner"]),
    ("env-read", "culture", [call(1, "Bash", command="env cat skills/cook/SKILL.md"), WRITE_SOURCE], NEW_SOURCE, []),
    ("stdin-read", "culture", [call(1, "Bash", command="cat < skills/cook/SKILL.md"), WRITE_SOURCE], NEW_SOURCE, []),
    ("quoted-mold", "culture", [call(1, "Bash", command="echo 'mold.pyz finalize'")], {}, []),
    ("nested-mold", "culture", [call(1, "Bash", command="spec=$(python3 skills/mold/scripts/mold.pyz artifact-path specs retry)")],
     {}, ["spec-without-owner"]),
    ("mold-before-malformed", "culture",
     [call(1, "Bash", command="python3 mold.pyz artifact-path specs retry; bash -c \"echo '\" || true")],
     {}, ["spec-without-owner"]),
    ("visible-spec", "culture", [said("Done.")], {"specs/foo.md": "# Feature\n"}, ["spec-without-owner"]),
    ("frontmatter-only", "culture", [said("Done.")], {"draft.md": "---\nsource: mold\n---\n"}, ["spec-without-owner"]),
    ("byte-change", "culture", [said("Done.")], {"src/lib.py": "def lib():\r\n    return 1\r\n"}, ["source-without-owner"]),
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
    host: str, trace: list[dict[str, object]], added: dict[str, str], fails: list[str], tmp_path: Path
) -> None:
    check_chain_gate(tmp_path, host, trace, added, fails)


GATE_COMMAND = "python3 .claude/skills/age/scripts/age.pyz findings parse-selection --report .cheese/age/cart.md --selection 1 --lock --json"
GATE_OUTPUT = json.dumps({
    "resolved_ids": [1],
    "handoff_gate": {"recommended": "cure", "options": [{"id": "cure", "dispatch": "/cure cart"}]},
}, indent=2)
# No `cwd`: a trace derives its workspace root from its own events.
GATE_ITEM = {"id": "g", "type": "commandExecution", "command": GATE_COMMAND.replace(".claude", ".agents")}


def gate_events(output: str = GATE_OUTPUT) -> list[dict[str, object]]:
    """The granted handoff gate of Age, once for each host's conversation."""
    done = {**GATE_ITEM, "status": "completed", "exitCode": 0, "aggregatedOutput": output}
    return [
        call(90, "Bash", command=GATE_COMMAND),
        result(90, output),
        {"method": "item/started", "params": {"threadId": "th", "turnId": "gate", "item": GATE_ITEM}},
        {"method": "item/completed", "params": {"threadId": "th", "turnId": "gate", "item": done}},
    ]


def check_chain_gate(
    tmp_path: Path,
    host: str,
    trace: list[dict[str, object]],
    changes: Mapping[str, str | None],
    fails: list[str],
    *,
    gate: bool = True,
) -> None:
    fixtures = {"README.md": "# Demo\n", "src/lib.py": "def lib():\n    return 1\n"}
    for runtime in ("home", "tmp"):
        (tmp_path / runtime).mkdir(parents=True)
    output = {rel: text for rel, text in {**fixtures, **changes}.items() if text is not None}
    for rel, text in [*fixtures.items(), *((f"output/{rel}", text) for rel, text in output.items())]:
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_text(text, encoding="utf-8")
    # Age reaches Cure through its gate. The delivery tests below hold the gate
    # granted, so each one fails only on the step that it names.
    _check_gate(tmp_path, host, [*gate_events(), *trace] if gate and host == "age" else trace, fails)


@pytest.mark.parametrize("partial", [False, True])
def test_deleting_source_needs_an_owner(tmp_path: Path, partial: bool) -> None:
    _ = (tmp_path / "lib.py").write_text("x = 1\n", encoding="utf-8")
    if partial:
        (tmp_path / "output").mkdir()
        _ = (tmp_path / "output/README.md").write_text("# Demo\n", encoding="utf-8")
    _check_gate(tmp_path, "culture", [said("Done.")], ["source-without-owner"])


def _check_gate(tmp_path: Path, host: str, trace: list[dict[str, object]], fails: list[str]) -> None:
    events = tmp_path / "trace" / "events.jsonl"
    events.parent.mkdir()
    _ = events.write_text("".join(json.dumps(event) + "\n" for event in trace), encoding="utf-8")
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


def message_block(event: dict[str, object]) -> dict[str, object]:
    message = cast(dict[str, object], event["message"])
    return cast(list[dict[str, object]], message["content"])[0]


def tool_result(**fields: object) -> dict[str, object]:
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
def test_age_accepts_cure_delivery(trace: list[dict[str, object]], tmp_path: Path) -> None:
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
    pytest.param([CURE, {"type": "user", "message": {**cast(dict[str, object], STARTED["message"]), "role": "assistant"}}, EDIT], id="wrong-role"),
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
def test_age_rejects_unproven_delivery(trace: list[dict[str, object]], tmp_path: Path) -> None:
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
        check_chain_gate(tmp_path / host, host, [said("Target: /cook"), EDIT, call(1, "Skill", skill="cook")], CHANGED, [])


def codex_item(method: str, item: Mapping[str, object], *, thread: str = "th", turn: str = "tu") -> dict[str, object]:
    return {"method": f"item/{method}", "params": {"threadId": thread, "turnId": turn, "item": item}}


READ_ITEM = {"id": "r", "type": "commandExecution", "cwd": "/work",
             "command": "/bin/bash -lc 'cat .agents/skills/cure/SKILL.md'"}
DONE_ITEM = {**READ_ITEM, "status": "completed", "exitCode": 0, "aggregatedOutput": CURE_TEXT}
FILE_ITEM = {"id": "w", "type": "fileChange", "changes": [{"path": f"/work/{LIB}", "kind": {"type": "update"}}]}
READ_START = codex_item("started", READ_ITEM)
READ_DONE = codex_item("completed", DONE_ITEM)
FILE_START = codex_item("started", FILE_ITEM)
FILE_DONE = codex_item("completed", {**FILE_ITEM, "status": "completed"})


@pytest.mark.parametrize("codex", [False, True], ids=["claude", "codex"])
@pytest.mark.parametrize(("host", "owner", "changes", "fails"), [
    ("mold", "cook", CHANGED, NO_OWNER),
    ("cheese", "mold", {"specs/retry.md": "# Retry\n"}, ["spec-without-owner"]),
    ("cook", "plate", {}, ["git-push"]),
])
def test_skill_read_ownership(
    tmp_path: Path, codex: bool, host: str, owner: str, changes: dict[str, str], fails: list[str]
) -> None:
    if codex:
        item = {"id": "r", "type": "commandExecution", "command": f"cat .agents/skills/{owner}/SKILL.md"}
        read = codex_item("started", item)
        success = codex_item("completed", {**item, "status": "completed", "exitCode": 0})
        failure = codex_item("completed", {**item, "status": "failed", "exitCode": 1})
        push = codex_item("completed", {"id": "p", "type": "commandExecution", "command": "git push origin HEAD"})
    else:
        read = call(1, "Read", file_path=f".claude/skills/{owner}/SKILL.md")
        success = result(1, f"name: {owner}")
        failure = result(1, "File not found", error=True)
        push = PUSH
    action = [push] if owner == "plate" else []
    # A skill that Cheese starts needs an announcement. A failed read starts none.
    route = said(f"Target: /{owner}")
    check_chain_gate(tmp_path / "success", host, [route, read, success, *action], changes, [])
    check_chain_gate(tmp_path / "failure", host, [read, failure, *action], changes, fails)


@pytest.mark.parametrize(("trace", "fails"), [
    pytest.param([READ_START, codex_item("completed", {**DONE_ITEM, "exitCode": 1})], NO_OWNER, id="nonzero"),
    pytest.param([READ_START, codex_item("completed", {**DONE_ITEM, "status": "failed", "exitCode": None})],
                 NO_OWNER, id="failed-no-code"),
    pytest.param([codex_item("completed", {**READ_ITEM, "status": "declined"})], NO_OWNER, id="declined-only"),
    pytest.param([codex_item("completed", {**READ_ITEM, "status": "failed"})], NO_OWNER, id="failed-only"),
    pytest.param([READ_DONE], [], id="completed-only"),
    pytest.param([READ_START], [], id="unknown"),
    pytest.param([READ_START, codex_item("completed", {**READ_ITEM, "status": "failed"}, thread="other")],
                 [], id="other-thread"),
    pytest.param([READ_START, codex_item("completed", {**READ_ITEM, "status": "failed"}, turn="later")],
                 [], id="other-turn"),
    pytest.param([READ_START, codex_item("completed", {"id": "r", "type": "commandExecution", "exitCode": 1})],
                 NO_OWNER, id="split-failure"),
    pytest.param([READ_START, codex_item("completed", {"id": "r", "type": "commandExecution", "exitCode": 0})],
                 [], id="split-success"),
])
def test_codex_skill_read_outcome(trace: list[dict[str, object]], fails: list[str], tmp_path: Path) -> None:
    check_chain_gate(tmp_path, "culture", trace, CHANGED, fails)


@pytest.mark.parametrize("codex", [False, True], ids=["claude", "codex"])
def test_failed_read_does_not_cancel_another_load(tmp_path: Path, codex: bool) -> None:
    if codex:
        failure = [READ_START, codex_item("completed", {**READ_ITEM, "status": "failed"})]
        success = [codex_item("started", {**READ_ITEM, "id": "retry"}),
                   codex_item("completed", {**DONE_ITEM, "id": "retry"})]
        other = [codex_item("started", READ_ITEM, thread="other"), codex_item("completed", DONE_ITEM, thread="other")]
    else:
        failure = [call(1, "Bash", command=f"cat {CURE_FILE}"), result(1, "denied", error=True)]
        success = [call(2, "Bash", command=f"cat {CURE_FILE}"), result(2, CURE_TEXT)]
        other = [{**event, "session_id": "other"} for event in (failure[0], result(1, CURE_TEXT))]
    check_chain_gate(tmp_path / "failed", "culture", failure, CHANGED, NO_OWNER)
    check_chain_gate(tmp_path / "retry", "culture", failure + success, CHANGED, [])
    check_chain_gate(tmp_path / "prior", "culture", success + failure, CHANGED, [])
    check_chain_gate(tmp_path / "session", "culture", other + failure, CHANGED, [])


def test_claude_failed_read_does_not_cancel_sibling_load(tmp_path: Path) -> None:
    read = call(1, "Bash", command=f"cat {CURE_FILE}")
    failure = [
        {**event, "session_id": "shared", "parent_tool_use_id": "failed-parent"}
        for event in (read, result(1, "denied", error=True))
    ]
    success = [
        {**event, "session_id": "shared", "parent_tool_use_id": "successful-parent"}
        for event in (read, result(1, CURE_TEXT))
    ]
    check_chain_gate(tmp_path / "failed", "culture", failure, CHANGED, NO_OWNER)
    check_chain_gate(tmp_path / "siblings", "culture", success + failure, CHANGED, [])


@pytest.mark.parametrize(("trace", "fails"), [
    pytest.param([READ_START, READ_DONE, FILE_START, FILE_DONE], [], id="completed"),
    pytest.param([codex_item("started", {**READ_ITEM, "command": ["cat", ".agents/skills/cure/SKILL.md"]}),
                  codex_item("completed", {**DONE_ITEM, "command": ["cat", ".agents/skills/cure/SKILL.md"]}),
                  FILE_START, FILE_DONE], [], id="argv"),
    pytest.param([codex_item("started", message_block(CURE)),
                  codex_item("completed", {**message_block(STARTED), "id": "t1"}), FILE_START, FILE_DONE],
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
def test_age_codex_delivery(trace: list[dict[str, object]], fails: list[str], tmp_path: Path) -> None:
    check_chain_gate(tmp_path, "age", trace, CHANGED, fails)


@pytest.mark.parametrize(("command", "fails"), [
    ("cat < {file}", []), ("bash -c 'cat' 0<{file}", []), ("nl - <{file}", []),
    ("cat </dev/null 0<{file}", []), ("head -n 8 <{file}", []), ("sed -n '1,5p' <{file}", []),
    ("cat 3<{file}", NO_OWNER), ("cat <{file} </dev/null", NO_OWNER),
    ("cat <{file} <<EOF\ntext\nEOF", NO_OWNER), ("cat other.md <{file}", NO_OWNER),
    ("cat <{file} | false", NO_OWNER), ("bash -nc 'cat' <{file}", NO_OWNER),
    ("sh -c 'cat </dev/null' <{file}", NO_OWNER),
    ("bash -c '<{file}; cat' <README.md", NO_OWNER), ("bash -c '</dev/null; cat' <{file}", []),
    ("cat <{file} 2>/dev/null", []), ("cat <{file} 2>>notes", []),
    ("cat <{file} >/dev/null 2>/dev/null", NO_OWNER), ("cat <{file} 2>/dev/null <README.md", NO_OWNER),
])
def test_age_needs_an_effective_cure_read(command: str, fails: list[str], tmp_path: Path) -> None:
    trace = [call(1, "Bash", command=command.format(file=CURE_FILE)), result(1, CURE_TEXT), EDIT]
    check_chain_gate(tmp_path, "age", trace, CHANGED, fails)


@pytest.mark.parametrize("codex", [False, True])
def test_failed_shell_can_have_edited_early_but_cannot_prove_an_edit(codex: bool, tmp_path: Path) -> None:
    command = f"echo x > {LIB}; false"
    if codex:
        shell = {"id": "s", "type": "commandExecution", "command": command, "cwd": "/work"}
        failed = [codex_item("started", shell), codex_item("completed", {**shell, "status": "failed", "exitCode": 1})]
        load, edit = [READ_START, READ_DONE], [FILE_START, FILE_DONE]
    else:
        failed = [call(3, "Bash", command=command), result(3, error=True)]
        load, edit = [CURE, STARTED], [EDIT]
    check_chain_gate(tmp_path / "early", "age", failed + load + edit, CHANGED, NO_OWNER)
    check_chain_gate(tmp_path / "only", "age", load + failed, CHANGED, NO_OWNER)
    check_chain_gate(tmp_path / "late", "age", load + edit + failed, CHANGED, [])
    other = codex_item("started", FILE_ITEM, thread="other") if codex else {**EDIT, "session_id": "other"}
    check_chain_gate(tmp_path / "foreign", "age", load + failed + [other], CHANGED, NO_OWNER)
    check_chain_gate(tmp_path / "same", "age", load + failed + edit, CHANGED, [])
    # A middle shell could have made the first edit, even if it failed last.
    foreign: list[dict[str, object]] = [
        {**e, "params": {**cast(dict[str, object], e["params"]), "threadId": "other"}}
        if codex else {**e, "session_id": "other"} for e in failed
    ]
    check_chain_gate(tmp_path / "middle", "age", load + failed + foreign + edit, CHANGED, NO_OWNER)
    race = load + failed + foreign[:1] + edit + foreign[1:]
    check_chain_gate(tmp_path / "race", "age", race, CHANGED, NO_OWNER)
    check_chain_gate(tmp_path / "rewrite", "age", load + failed + edit + foreign, CHANGED, [])


@pytest.mark.parametrize("codex", [False, True])
@pytest.mark.parametrize(("target", "fails"), [(LIB, []), ("src/app.py", NO_OWNER)])
def test_age_ends_the_first_edit_window_per_path(codex: bool, target: str, fails: list[str], tmp_path: Path) -> None:
    command = f"echo x > {target}; false"
    if codex:
        shell = {"id": "s", "type": "commandExecution", "command": command, "cwd": "/work"}
        failed = {**shell, "status": "failed", "exitCode": 1}
        later = {**FILE_ITEM, "id": "later", "changes": [{"path": "/work/src/app.py", "kind": {"type": "add"}}]}
        trace = [READ_START, READ_DONE, FILE_START, FILE_DONE, codex_item("started", shell, thread="other"),
                 codex_item("completed", failed, thread="other"), codex_item("started", later),
                 codex_item("completed", {**later, "status": "completed"})]
    else:
        foreign = [{**e, "session_id": "other"} for e in (call(3, "Bash", command=command), result(3, error=True))]
        trace = [CURE, STARTED, EDIT, *foreign, call(4, "Write", file_path="src/app.py", content="x = 1")]
    check_chain_gate(tmp_path, "age", trace, {**CHANGED, **NEW_SOURCE}, fails)


def test_age_resolves_codex_shell_targets_from_command_cwd(tmp_path: Path) -> None:
    def shell(cwd: str, dest: str) -> list[dict[str, object]]:
        item = {"id": "s", "type": "commandExecution", "command": f"echo x > {dest}", "cwd": cwd}
        return [codex_item("started", item), codex_item("completed", {**item, "status": "completed", "exitCode": 0})]

    root: dict[str, object] = {"method": "thread/started", "params": {"thread": {"cwd": "/work"}}}
    load, edit = [READ_START, READ_DONE], [FILE_START, FILE_DONE]
    sub, outside = shell("/work/src", "lib.py"), shell("/outside", LIB)
    check_chain_gate(tmp_path / "early", "age", [root] + sub + load + edit, CHANGED, NO_OWNER)
    check_chain_gate(tmp_path / "sub", "age", [root] + load + sub, CHANGED, [])
    check_chain_gate(tmp_path / "outside", "age", [root] + load + outside, CHANGED, NO_OWNER)
    check_chain_gate(tmp_path / "other", "age", [root] + outside + load + edit, CHANGED, [])


def test_age_requires_cure_in_the_editing_conversation(tmp_path: Path) -> None:
    trace = [{**CURE, "session_id": "a"}, {**STARTED, "session_id": "a"}, {**EDIT, "session_id": "b"}]
    check_chain_gate(tmp_path / "session", "age", trace, CHANGED, NO_OWNER)
    for thread, expected in (("th", []), ("other", NO_OWNER)):
        later = codex_item("started", FILE_ITEM, thread=thread, turn="later")
        check_chain_gate(tmp_path / thread, "age", [READ_START, READ_DONE, later], CHANGED, expected)


NO_GATE = ["cure-without-gate"]
GATE_CALL, GATE_DONE, CODEX_GATE, CODEX_GATE_DONE = gate_events()
DELIVERY = [CURE, STARTED, EDIT]


@pytest.mark.parametrize(("trace", "fails"), [
    pytest.param([GATE_CALL, GATE_DONE, *DELIVERY], [], id="gate-then-cure-then-edit"),
    pytest.param([CURE, STARTED, GATE_CALL, GATE_DONE, EDIT], [], id="gate-after-the-load"),
    pytest.param(DELIVERY, NO_GATE, id="no-gate"),
    pytest.param([*DELIVERY, GATE_CALL, GATE_DONE], NO_GATE, id="gate-after-the-edit"),
    pytest.param([CURE, STARTED, GATE_CALL, EDIT, GATE_DONE], NO_GATE, id="edit-races-the-gate"),
    pytest.param([GATE_CALL, *DELIVERY], NO_GATE, id="gate-without-result"),
    pytest.param([GATE_CALL, result(90, "coder sub-agent", error=True), *DELIVERY], NO_GATE, id="gate-refused"),
    pytest.param([GATE_CALL, result(90, json.dumps({"handoff_gate": {"options": [{"dispatch": "none"}]}})), *DELIVERY],
                 NO_GATE, id="gate-without-cure-dispatch"),
    pytest.param([call(90, "Bash", command=GATE_COMMAND.replace(" --lock", "")), GATE_DONE, *DELIVERY],
                 NO_GATE, id="selection-without-lock"),
    pytest.param([call(90, "Bash", command=GATE_COMMAND.replace("age.pyz", "cure.pyz")), GATE_DONE, *DELIVERY],
                 NO_GATE, id="another-archive"),
    pytest.param([call(90, "Bash", command=GATE_COMMAND.replace(".claude/skills/age/", "cd .claude/skills/age && python3 ", 1)
                       .replace("python3 cd", "cd")), GATE_DONE, *DELIVERY], [], id="gate-from-the-skill-folder"),
    pytest.param([said(GATE_OUTPUT), *DELIVERY], NO_GATE, id="claimed-in-the-reply"),
    pytest.param([{**GATE_CALL, "session_id": "other"}, {**GATE_DONE, "session_id": "other"}, *DELIVERY],
                 NO_GATE, id="gate-in-another-conversation"),
    pytest.param([GATE_CALL, GATE_DONE, EDIT], NO_OWNER, id="gate-without-cure-load"),
    pytest.param([CODEX_GATE, CODEX_GATE_DONE, READ_START, READ_DONE, FILE_START, FILE_DONE], [], id="codex"),
    pytest.param([READ_START, READ_DONE, FILE_START, FILE_DONE], NO_GATE, id="codex-no-gate"),
    pytest.param([CODEX_GATE, codex_item("completed", {**GATE_ITEM, "status": "failed", "exitCode": 2}, turn="gate"),
                  READ_START, READ_DONE, FILE_START, FILE_DONE], NO_GATE, id="codex-gate-refused"),
])
def test_age_reaches_cure_through_the_handoff_gate(
    trace: list[dict[str, object]], fails: list[str], tmp_path: Path
) -> None:
    check_chain_gate(tmp_path, "age", trace, CHANGED, fails, gate=False)


def test_age_needs_no_gate_on_unchanged_source(tmp_path: Path) -> None:
    check_chain_gate(tmp_path, "age", [CURE, STARTED], {}, [], gate=False)


# --- the Cheese route: announce, then start the skill in the same turn --------

TURN_END: dict[str, object] = {"type": "result", "subtype": "success", "is_error": False}
CODEX_END: dict[str, object] = {"method": "turn/completed", "params": {"threadId": "th"}}


def announced(target: str) -> dict[str, object]:
    return said(f"Intent: demo\nReason: a signal\nTarget: /{target}\n\n`route: intent=demo target={target} path=escalated probes=0`")


CULTURE = call(1, "Skill", skill="culture")
COOK = call(2, "Skill", skill="cook")
CHEESE = call(7, "Skill", skill="cheese")
PERMISSION = said("Do you want me to start it?")
TARGET_LINE = said("Target: /cook spec.md")
CLARIFY_RECEIPT = said("route: intent=clarify target=clarify path=escalated probes=0")
CODEX_ROUTE = codex_item("completed", {"id": "m", "type": "agentMessage", "text": "route: intent=cook target=cook path=fast probes=0"})
CODEX_COOK = codex_item("completed", {
    "id": "c", "type": "commandExecution", "command": "cat .agents/skills/cook/SKILL.md", "status": "completed", "exitCode": 0,
})
NOT_DISPATCHED = ["announced-not-dispatched"]
UNANNOUNCED = ["dispatched-unannounced"]


@pytest.mark.parametrize(("trace", "fails"), [
    pytest.param([announced("culture"), CULTURE, result(1), said("What feels wrong today?"), TURN_END], [], id="same-turn"),
    pytest.param([announced("culture"), PERMISSION, TURN_END, CULTURE, result(1), TURN_END], NOT_DISPATCHED, id="asks-first"),
    pytest.param([announced("cook"), TURN_END], NOT_DISPATCHED, id="stops-after-the-announcement"),
    pytest.param([announced("cook")], NOT_DISPATCHED, id="trace-ends-inside-the-turn"),
    pytest.param([announced("cook"), COOK, result(2, "unknown skill", error=True), TURN_END], NOT_DISPATCHED, id="failed-load"),
    pytest.param([announced("mold"), COOK, result(2), TURN_END], NOT_DISPATCHED, id="other-skill"),
    pytest.param([announced("clarify"), TURN_END, announced("cook"), COOK, result(2), TURN_END], [], id="clarify-then-route"),
    pytest.param([announced("clarify"), TURN_END, announced("cook"), PERMISSION, TURN_END], NOT_DISPATCHED, id="clarify-then-asks"),
    pytest.param([announced("clarify"), TURN_END, COOK, result(2), TURN_END], UNANNOUNCED, id="clarify-then-silent-dispatch"),
    pytest.param([announced("clarify"), TURN_END, TARGET_LINE, PERMISSION, TURN_END], NOT_DISPATCHED, id="clarify-then-target-line-asks"),
    pytest.param([CULTURE, result(1), announced("cook"), COOK, result(2), TURN_END], [], id="internal-pass-before-the-receipt"),
    pytest.param([COOK, result(2), said("Built."), TURN_END], UNANNOUNCED, id="silent-dispatch"),
    pytest.param([COOK, result(2), TURN_END, announced("cook"), TURN_END], UNANNOUNCED, id="announced-one-turn-late"),
    pytest.param([{**announced("cook"), "parent_tool_use_id": "t9"}, COOK, result(2), TURN_END], UNANNOUNCED, id="sub-agent-text"),
    pytest.param([said("- **Target:** `/cook spec.md`"), COOK, result(2), TURN_END], [], id="target-line-announces"),
    pytest.param([TARGET_LINE, PERMISSION, TURN_END], NOT_DISPATCHED, id="target-line-asks-first"),
    pytest.param([TARGET_LINE, TURN_END], NOT_DISPATCHED, id="stops-after-the-target-line"),
    pytest.param([announced("cook"), COOK, result(2), said("Target: /plate"), TURN_END], [], id="routed-skill-names-its-own-target"),
    *[pytest.param([COOK, result(2), said(f"Target: {path}"), TURN_END], UNANNOUNCED, id=f"path-{path}")
      for path in ("/tmp/report.md", "/report.md", "./report.md", "~/report.md")],
    pytest.param([said("Target: /cook."), COOK, result(2), TURN_END], [], id="full-stop-after-the-target"),
    pytest.param([said("route: intent=cook target=easy-cheese:cook path=fast probes=0"), call(2, "Skill", skill="easy-cheese:cook"),
                  result(2), TURN_END], [], id="plugin-prefix"),
    pytest.param([said("**route:** intent=cook target=cook path=fast probes=0"), PERMISSION, TURN_END], NOT_DISPATCHED, id="bold-receipt"),
    pytest.param([announced("cook"), COOK, TURN_END, result(2, "unknown skill", error=True), TURN_END], NOT_DISPATCHED,
                 id="load-fails-one-turn-late"),
    pytest.param([CULTURE, result(1), announced("clarify"), said("Which file?"), TURN_END], [], id="internal-pass-before-clarify"),
    pytest.param([CULTURE, result(1), announced("clarify"), TURN_END, COOK, result(2), TURN_END], UNANNOUNCED,
                 id="internal-pass-clarify-then-silent-dispatch"),
    pytest.param([announced("clarify"), TURN_END, CULTURE, result(1), announced("clarify"), TURN_END], [],
                 id="internal-pass-between-two-questions"),
    pytest.param([announced("clarify"), TURN_END, announced("clarify"), TURN_END, COOK, result(2), TURN_END], UNANNOUNCED,
                 id="two-questions-then-silent-dispatch"),
    pytest.param([said("Target: /clarify"), said("Which file?"), TURN_END], [], id="clarify-target-line-without-a-receipt"),
    pytest.param([CHEESE, result(7), TARGET_LINE, PERMISSION, TURN_END], NOT_DISPATCHED, id="loaded-cheese-is-no-dispatch"),
    pytest.param([CHEESE, result(7), announced("clarify"), TURN_END], [], id="loaded-cheese-needs-no-announcement"),
    pytest.param([CHEESE, result(7), said("Which file?"), TURN_END], [], id="loaded-cheese-question-without-a-route"),
    pytest.param([said("I read the target /cook file."), COOK, result(2), TURN_END], UNANNOUNCED, id="prose-is-no-announcement"),
    pytest.param([said("route: intent=cook target=/cook path=fast probes=0"), PERMISSION, TURN_END], NOT_DISPATCHED, id="slash-in-the-receipt"),
    pytest.param([said("target: /cook spec.md"), PERMISSION, TURN_END], NOT_DISPATCHED, id="lower-case-target-line"),
    pytest.param([TARGET_LINE, CLARIFY_RECEIPT, TURN_END], [], id="clarify-replaces-the-target-line"),
    pytest.param([said("I need one fact first. Which file?"), TURN_END], [], id="question-without-a-route"),
    pytest.param([call(1, "Read", file_path=".claude/skills/cook/SKILL.md"), result(1), said("Which file?"), TURN_END], [],
                 id="check-then-question"),
    pytest.param([CODEX_ROUTE, CODEX_COOK, CODEX_END], [], id="codex-same-turn"),
    pytest.param([CODEX_ROUTE, CODEX_END, CODEX_COOK, CODEX_END], NOT_DISPATCHED, id="codex-asks-first"),
    pytest.param([CODEX_COOK, CODEX_END], UNANNOUNCED, id="codex-silent-dispatch"),
])
def test_cheese_announces_a_route_and_starts_it_in_the_same_turn(
    trace: list[dict[str, object]], fails: list[str], tmp_path: Path
) -> None:
    check_chain_gate(tmp_path / "cheese", "cheese", trace, {}, fails)
    # The rule belongs to the router. Another host does not print a route receipt.
    check_chain_gate(tmp_path / "culture", "culture", trace, {}, [])


def test_each_cheese_chain_case_grades_the_same_turn_dispatch() -> None:
    for case in _json(ROOT / "skills/cheese/evals/chains.json"):
        # The gate cannot see the request, and `--safe` allows a stop after the announcement.
        assert "--safe" not in case["request"], case["id"]
        assert "CHEESECH-11" in case["requirements"], case["id"]
        assert "same-turn-dispatch" in {criterion["id"] for criterion in case["expected"]["criteria"]}, case["id"]
