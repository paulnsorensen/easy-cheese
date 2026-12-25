"""Check a drafted PR body against the mechanical rules of the body contract."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import fromargs

from easy_cheese.shared.choices_table import CHOICES_COLUMNS
from easy_cheese.shared.git_utils import run_git
from easy_cheese.shared.publication import BoundedReadOverflow, read_bounded
from easy_cheese.skills.plate.diagram_trigger import FLOW_DIAGRAM, DiagramNeed, decide, parse_name_status

_MAX_BODY_BYTES = 200_000
MAX_LINES = 40
DEFAULT_HEADINGS = (
    "## Why",
    "## What changed",
    "## Non-obvious changes",
    "## How to verify",
    "## Risk",
)
_STACK_SHAPES = {"stacked_linear", "diamond_stack"}
_FLAT_SHAPE = "orthogonal_flat"
_SHAPES = _STACK_SHAPES | {"single", _FLAT_SHAPE}
_PLATED = re.compile(r"^Plated as (?P<shape>[a-z_]+): \S", re.MULTILINE)
_STACK_LINE = re.compile(r"^Stack: \d+ of \d+", re.MULTILINE)
_NO_DIAGRAM = re.compile(r"^Diagram: none, \S", re.MULTILINE)
_MERMAID_FENCE = re.compile(r"^(`{3,}|~{3,})\s*mermaid\b")
_PR_REF = re.compile(r"(?<![\w:#])#\d+\b")
_STYLE_LINE = re.compile(r"^\s*(style|classDef|linkStyle|class)\b")
_THIS_PR = re.compile(r"\bthis PR\b", re.IGNORECASE)
_CHECKLIST = re.compile(r"^\s*[-*] \[[ xX]\]")
_FILLER = re.compile(
    r"\b(comprehensive|robust|seamless(ly)?|leverag(e|es|ed|ing)|significantly|dramatically)\b",
    re.IGNORECASE,
)


def _blocks(lines: list[str]) -> list[tuple[int, int]]:
    """Return the (open, close) line indexes of every closed backtick or tilde mermaid fence."""
    blocks: list[tuple[int, int]] = []
    start: int | None = None
    fence = ""
    for index, line in enumerate(lines):
        stripped = line.strip()
        if start is None:
            opened = _MERMAID_FENCE.match(stripped)
            if opened is not None:
                start, fence = index, opened.group(1)
        elif stripped.startswith(fence) and not stripped.strip(fence[0]):
            blocks.append((start, index))
            start = None
    return blocks


def _split_first_diagram(lines: list[str]) -> tuple[list[str], list[str]]:
    """Return (lines outside the first mermaid block, lines of that block)."""
    for start, end in _blocks(lines)[:1]:
        return lines[:start] + lines[end + 1 :], lines[start : end + 1]
    return lines, []


def _headings(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.startswith("## ")]


def _diagrams(lines: list[str]) -> list[list[str]]:
    """Return the content lines of every closed mermaid block."""
    return [lines[start + 1 : end] for start, end in _blocks(lines)]


def _statements(block: list[str]) -> list[str]:
    """Return the diagram lines without the frontmatter, `%%` directives and comments, or blanks."""
    content = [line.strip() for line in block]
    if content and content[0] == "---":
        if "---" not in content[1:]:
            return []
        content = content[content.index("---", 1) + 1 :]
    return [line for line in content if line and not line.startswith("%%")]


def _header(block: list[str]) -> str:
    """Return the diagram type header: the first statement line."""
    statements = _statements(block)
    return statements[0].split(maxsplit=1)[0] if statements else ""


def _draws(diagrams: list[list[str]], kind: str) -> bool:
    """Return whether any mermaid block's type header names `kind`."""
    # Mermaid reads `graph` as an alias of `flowchart`.
    kinds = (kind, "graph") if kind == "flowchart" else (kind,)
    return any(_header(block) in kinds for block in diagrams)


def _pr_refs(block: list[str]) -> set[str]:
    """Return the `#<n>` PR references in a mermaid block's statements, outside hex colors."""
    return {
        hit.group(0)
        for line in _statements(block)
        if not _STYLE_LINE.match(line)
        for hit in _PR_REF.finditer(line)
    }


def plated_shape(body: str) -> str | None:
    plated = _PLATED.search(body)
    return None if plated is None else plated.group("shape")


def check_body(
    body: str,
    *,
    stack_layer: bool = False,
    template: str | None = None,
    need: DiagramNeed | None = None,
) -> list[str]:
    """Return every violated mechanical rule of the body contract."""
    errors: list[str] = []
    lines = body.splitlines()
    outside, _ = _split_first_diagram(lines)
    diagrams = _diagrams(lines)

    counted = [line for line in outside if line.strip() and not _CHECKLIST.match(line)]
    if len(counted) > MAX_LINES:
        errors.append(f"body has {len(counted)} non-blank lines; the cap is {MAX_LINES}")

    required = tuple(_headings(template)) if template is not None else DEFAULT_HEADINGS
    present = set(_headings(body))
    errors.extend(f"missing heading: {heading}" for heading in required if heading not in present)

    shape = plated_shape(body)
    if shape not in _SHAPES:
        errors.append("missing topology line: Plated as <shape>: <reason>")
    elif stack_layer and shape not in _STACK_SHAPES:
        errors.append(f"stack layer needs a stacked shape, got Plated as {shape}")

    if stack_layer:
        if _STACK_LINE.search(body) is None:
            errors.append("stack layer needs a line: Stack: <n> of <total>")

    # A chart of PRs repeats the Stack line and shows no code structure.
    for block in diagrams:
        refs = _pr_refs(block)
        if len(refs) >= 2 or any(_THIS_PR.search(line) for line in _statements(block)):
            named = f" ({', '.join(sorted(refs))})" if len(refs) >= 2 else ""
            errors.append(
                f"mermaid block draws PRs{named}, not code; the Stack line gives the order, so remove it"
            )

    if (
        need is not None
        and need.kind is not None
        and not _draws(diagrams, need.kind)
        and _NO_DIAGRAM.search(body) is None
    ):
        errors.append(
            f"diff needs a mermaid {need.kind} ({need.reason}); add one, or a line: Diagram: none, <reason>"
        )

    for number, line in enumerate(lines, start=1):
        hit = _FILLER.search(line)
        if hit is not None:
            errors.append(f"line {number}: filler word {hit.group(0)!r}")
    return errors


def _section_lines(text: str, heading: str) -> list[str]:
    """Return the stripped lines under the `## <heading>` section, which ends at the next `##` heading.

    A heading matches in any case and without trailing `.!?:;`, as in the spec gate.
    """
    lines: list[str] = []
    inside = False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line[3:].strip().rstrip(".!?:;").strip().lower() == heading.lower()
        elif inside:
            lines.append(line.strip())
    return lines


def _decisions_rows(spec: str) -> list[dict[str, str]] | None:
    """Return the choices-table rows under the spec's `## Decisions`, or None for a spec in the old form."""
    cells = [
        [cell.strip() for cell in line.strip("|").split("|")]
        for line in _section_lines(spec, "Decisions")
        if line.startswith("|")
    ]
    for index, header in enumerate(cells):
        if tuple(header) == CHOICES_COLUMNS:
            return [
                dict(zip(CHOICES_COLUMNS, row))
                for row in cells[index + 1 :]
                if len(row) == len(header) and not set("".join(row)) <= set("-: ")
            ]
    return None


def check_spec_choices(body: str, spec: str, spec_path: str) -> list[str]:
    """Return the answered questions, shown choices, and spec link that the body's `## Non-obvious changes` lacks."""
    text = "\n".join(_section_lines(body, "Non-obvious changes"))
    errors: list[str] = []
    for row in _decisions_rows(spec) or []:
        choice_id, step = row["Id"], row["Step"]
        if choice_id.startswith("F-"):
            message = f"missing answered question {choice_id} from the spec"
        elif choice_id.startswith("AD-") and step == "4":
            errors.append(f"Non-obvious changes: step-4 choice {choice_id} must be an asked question (F-n)")
            continue
        elif choice_id.startswith("AD-") and step in ("2", "3"):
            message = f"missing shown choice {choice_id}"
        else:
            continue
        if re.search(rf"(?<![\w-]){re.escape(choice_id)}(?![\w-])", text) is None:
            errors.append(f"Non-obvious changes: {message}")
    name = Path(spec_path).name
    if not any(re.search(rf"(?<![\w.-]){re.escape(ref)}(?![\w-])", text) for ref in (spec_path, name)):
        errors.append(f"Non-obvious changes: missing a link to the spec {name}")
    return errors


def _read(path: str) -> str:
    try:
        return read_bounded(Path(path), _MAX_BODY_BYTES).decode("utf-8")
    except (OSError, BoundedReadOverflow, UnicodeDecodeError) as error:
        raise fromargs.CliError(f"{path}: {error}", exit_code=2) from error


def _resolve_need(body: str, base: str) -> DiagramNeed | None:
    """Return the diagram need; run git only when the body does not already satisfy the rule."""
    if not base or base.startswith("-"):
        raise fromargs.CliError(f"--diagram-base must name a ref, got {base!r}", exit_code=2)
    shape = plated_shape(body)
    if shape == _FLAT_SHAPE:
        return decide([], shape=shape)
    if _NO_DIAGRAM.search(body) is not None or _draws(_diagrams(body.splitlines()), FLOW_DIAGRAM):
        return None
    return _diagram_need(base, shape)


def _diagram_need(base: str, shape: str | None) -> DiagramNeed:
    revisions = f"{base}...HEAD"
    result = run_git(["diff", "--name-status", "--find-renames", "-z", revisions])
    if result.returncode != 0:
        raise fromargs.CliError(f"git diff {revisions} failed: {result.stderr.strip()}", exit_code=2)
    try:
        changes = parse_name_status(result.stdout)
    except ValueError as error:
        raise fromargs.CliError(f"git diff {revisions}: {error}", exit_code=2) from error
    if not changes:
        # A PR always changes something, so an empty diff means the base is wrong.
        raise fromargs.CliError(f"git diff {revisions} lists no change; pass the PR base branch", exit_code=2)
    return decide(changes, shape=shape)


def check_cmd(
    body_file: str,
    *,
    stack_layer: bool = False,
    template_file: str | None = None,
    diagram_base: str | None = None,
    spec: str | None = None,
) -> dict[str, object]:
    """Check a drafted PR body against the mechanical rules of the body contract.

    Parameters
    ----------
    body_file
        Path to the drafted PR body.
    stack_layer
        Require a stacked shape and the stack position line.
    template_file
        Path to the repository PR template; its `##` headings replace the defaults.
    diagram_base
        Base ref; require the diagram that the paths changed in `<base>...HEAD` call for.
    spec
        Path to the spec; require each answered question and shown choice in `## Non-obvious changes`, and a link.
    """
    template = _read(template_file) if template_file is not None else None
    body = _read(body_file)
    need = None if diagram_base is None else _resolve_need(body, diagram_base)
    if need is not None and need.kind is None:
        print(f"diagram not required: {need.reason}", file=sys.stderr)
    errors = check_body(body, stack_layer=stack_layer, template=template, need=need)
    if spec is not None:
        errors.extend(check_spec_choices(body, _read(spec), spec))
    if errors:
        raise fromargs.CliError("\n".join(errors), exit_code=2)
    return {"valid": True}


def build_app() -> fromargs.App:
    return fromargs.App(
        "check-pr-body",
        help="Check a drafted PR body against the mechanical body-contract rules.",
        help_formatter="plain",
        default_command=check_cmd,
    )


def main(argv: list[str] | None = None) -> int:
    return build_app().run(argv)


if __name__ == "__main__":
    raise SystemExit(main())
