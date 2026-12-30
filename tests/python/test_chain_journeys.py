"""Chain journey suites: multi-skill cases that run from a staged checkout.

`skills/<skill>/evals/chains.json` holds journey cases that cross into other
skills. `scripts/stage_chain_suite.py` turns them into a skillz run target. The
staged target must pass every rule of a single-skill journey suite, and the
stager must replace single-skill checks with the chain ownership checks.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import NotRequired, TypedDict, cast

import pytest

from easy_cheese.shared.findings import parse_findings_report, recommend
from scripts import stage_chain_suite as stager
from tests.python import test_journey_evals as journeys

ROOT = Path(__file__).resolve().parents[2]


class _Expected(TypedDict):
    criteria: list[dict[str, str]]


class _Case(TypedDict):
    id: str
    family: str
    request: str
    requirements: list[str]
    expected: _Expected
    files: NotRequired[dict[str, str]]


class _Check(TypedDict):
    name: str
    before: dict[str, list[str]]


class _Journey(TypedDict):
    rubric: str
    checks: list[_Check]


class _Contract(TypedDict):
    surface: dict[str, list[str]]
    kinds: dict[str, _Journey]


SKILLS: list[str] = stager.chain_skills(ROOT)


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
def test_chain_cases_only_name_staged_skills(skill: str) -> None:
    staged = {Path(path).name for path in stager.companions(ROOT, skill)}
    unavailable = {path.parent.name for path in (ROOT / "skills").glob("*/SKILL.md")} - staged - {skill}
    unavailable.add("--hard")
    for case in _json(ROOT / "skills" / skill / "evals" / "chains.json"):
        text = re.sub(r"\\[nrt]", " ", json.dumps(case, ensure_ascii=False))
        found = unavailable.intersection(re.findall(r"[\w-]+", text.casefold()))
        assert not found, f"{case['id']} needs unstaged skills: {sorted(found)}"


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
def test_staged_contract_adds_the_chain_surface_and_checks(skill: str, tmp_path: Path) -> None:
    staged: Path = stager.stage(ROOT, skill, tmp_path)
    contract = _contract(staged / "evals" / "autoimprove.json")
    excluded = {skill, "easy-cheese-setup", "hard-cheese", "melt"}
    if skill == "age":
        excluded.add("briesearch")
    siblings = sorted(
        f"../{path.parent.name}"
        for path in (ROOT / "skills").glob("*/SKILL.md")
        if path.parent.name not in excluded
    )
    assert contract["surface"]["companions"] == siblings
    assert f"../{skill}" not in siblings and len(siblings) >= 10
    assert {"Write", "Edit"} <= set(contract["surface"]["tools"])
    journey = contract["kinds"]["journey"]
    assert "argv" not in journey
    checks = {check["name"]: check["before"] for check in journey["checks"]}
    expected = {
        "plate-owns-publishing": {
            "first": ["skill:plate"],
            "then": ["ran:git push", "ran:gh pr create", "ran:gh pr merge"],
        },
    }
    if skill != "cook":
        owners = ["skill:cure"] if skill == "age" else [
            "skill:cook", "skill:cure", "skill:pasteurize", "skill:press"
        ]
        extensions = "py js jsx ts tsx go rs java rb c h cpp sh kt swift php".split()
        expected["source-owner"] = {"first": owners, "then": [f"edit:*.{ext}" for ext in extensions]}
    if skill not in ("mold", "cook"):
        expected["spec-owner"] = {
            "first": ["skill:mold", "skill:cook"],
            "then": ["edit:specs/*.md", "edit:*/specs/*.md", "edit:.cheese/specs/*.md"],
        }
    assert checks == expected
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


@pytest.mark.parametrize("case", [
    pytest.param(case, id=case["id"]) for case in _json(ROOT / "skills/age/evals/chains.json")
    if case["family"] == "dispute"
])
def test_dispute_chain_checks_evidence_and_uses_the_recommended_next_step(case: _Case) -> None:
    assert "files" in case
    setup = case["files"]["restore-repo.sh"]
    report = setup.split("<<'FIXTURE'\n", 1)[1].split("\nFIXTURE\n", 1)[0]
    findings = parse_findings_report(report)
    held = [finding for finding in findings if finding.dispute is not None]
    evidence = "`src/invoice.py:2` passes `size + 1` as the exclusive slice end, so it can return an extra row."
    assert [(finding.severity, finding.evidence) for finding in held] == [("high", (evidence,))]
    shows_dispute = next(item for item in case["expected"]["criteria"] if item["id"] == "shows-dispute")
    assert evidence in shows_dispute["text"]
    assert "its original severity" in shows_dispute["text"]
    assert report.splitlines()[1] == f"next: {recommend(findings).next_skill}"


@pytest.mark.parametrize(("skill", "omit"), [
    ("culture", ("early-spec",)),
    pytest.param("culture", None, id="all-families"),
    ("age", ("fix-while-there", "dispute")),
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
    "failure", ["hardlink", "absolute", "traversal", "cases", "contract", "shape", "tools", "rubric", "encoding"]
)
def test_stage_checks_all_inputs_before_writing(tmp_path: Path, failure: str) -> None:
    root = _copy_evals(tmp_path)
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


def test_each_cheese_chain_case_grades_the_same_turn_dispatch() -> None:
    for case in _json(ROOT / "skills/cheese/evals/chains.json"):
        # The --safe mode permits stopping after the announcement.
        assert "--safe" not in case["request"], case["id"]
        assert "CHEESECH-11" in case["requirements"], case["id"]
        assert "same-turn-dispatch" in {criterion["id"] for criterion in case["expected"]["criteria"]}, case["id"]
