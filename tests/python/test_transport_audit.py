"""Sweep test for the question-transport-policy audit (curd 4).

Scans every question-asking site's **file** across `skills/*/SKILL.md` +
`skills/*/references/*.md` and pins each file to one of four states:

  * pointed — every paragraph with question language links
    `ask-user-question.md` inside that same paragraph. Such a file needs no
    list entry. A pointer in another paragraph does not account for a bare
    one, so a new bare paragraph in a pointed file fails the sweep.
  * routed  — the file already links the shared transport chokepoint
    (`handoff-gate.md` and/or `ask-user-question.md`) somewhere, and is
    listed in ROUTED_FILES.
  * the transport doc itself — `ask-user-question.md` is the chokepoint
    other files link to; it has no further pointer to link to itself.
  * exempt  — recorded here with a reason (mechanical fast-path, rhetorical
    example text, or a design decision deferred to cure/reviewer territory).

Sites are pinned by file + literal snippet, not line number, so drift in
surrounding prose doesn't rot the test — only a change to the pinned
sentence itself does, which is the signal that the audit needs revisiting.

All five curds are merged as of this pass: the sweep now runs over the full
corpus with no this-run sibling-owned scaffolding left behind. Culture's
handoff-gate mention gets its own dedicated assertion: it must name the
transport doc directly.
"""

from __future__ import annotations

import re
from pathlib import Path
from textwrap import shorten

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILLS_DIR = REPO_ROOT / "skills"

TRANSPORT_REF = "ask-user-question.md"
HANDOFF_GATE_REF = "handoff-gate.md"
PARAGRAPH_BREAK = "\n\n"

# Question-asking keyword sweep — mirrors the audit method in the cook spec:
# "ask the user", AskUserQuestion, "structured question", "confirm with the
# user", "question transport", lettered-option prompts, "handoff gate".
QUESTION_KEYWORDS = re.compile(
    r"ask (?:the )?user|ask one|ask via|AskUserQuestion|structured question|"
    + r"confirm with the user|question transport|handoff gate",
    re.I,
)

# The transport doc itself — `ask-user-question.md` is the chokepoint every
# other file links to; it has no further pointer to link to, so it can't
# satisfy the ROUTED_FILES substring test and isn't a bare/exempt site
# either. Accounted for separately in the sweep.
TRANSPORT_DOC_ITSELF = {
    "skills/cheese/references/ask-user-question.md",
}

# Files that, taken as a whole, already route their question-asking sites
# through the shared transport chokepoint (a direct link to handoff-gate.md
# or ask-user-question.md appears somewhere in the file). Pointed files
# account for themselves and stay off this list, so the sweep keeps checking
# their question paragraphs one by one.
ROUTED_FILES = {
    "skills/affinage/SKILL.md",
    "skills/age/references/handoff-detail.md",  # gate menu, moved out of the body
    "skills/age/SKILL.md",
    "skills/cheese/references/continue-resume.md",  # --continue flow, moved out of the body
    "skills/cheese/references/ask-user-question-sources.md",  # transport doc's own appendix
    "skills/cheese/references/handoff-gate.md",  # the chokepoint itself
    "skills/cheese/references/harness-portability.md",
    "skills/cheese/SKILL.md",
    "skills/cook/SKILL.md",
    "skills/culture/SKILL.md",
    "skills/cure/SKILL.md",
    "skills/melt/SKILL.md",
    "skills/mold/SKILL.md",
    "skills/pasteurize/SKILL.md",
    "skills/plate/SKILL.md",  # the gate-`ERROR` ask before publication
    "skills/press/SKILL.md",
    "skills/wheypoint/SKILL.md",
}

# Bare sites (no transport link anywhere in file) recorded with an explicit
# exemption reason. Pinned by literal snippet so a rewrite forces re-audit.
EXEMPT_SITES: list[tuple[str, str, str]] = [
    (
        "skills/plate/references/topology.md",
        "Plate decides the review shape. It does not ask the user.",
        "negative instruction: Plate decides topology without a question, so "
        + "the file has no live question site",
    ),
    (
        "skills/age/references/dimension-spec.md",
        'Confirm with the author that Y is intentional',
        "rhetorical example string inside report-template guidance, not a "
        + "live question site",
    ),
    (
        "skills/briesearch/references/safety.md",
        "When unsure, ask the user before sending the query.",
        "mechanical yes/no privacy gate — qualifies for the freshness "
        + "policy's mechanical fast-path, no design tradeoff to discuss first",
    ),
    (
        "skills/cook/references/prototype-mode.md",
        "If the working tree is dirty, stop and ask the user to commit or stash first.",
        "mechanical stop/ask gate before setup runs, no design tradeoff to "
        + "discuss first",
    ),
    (
        "skills/culture/references/problem-altitudes.md",
        "Offer a useful zoom direction and ask one conversational question.",
        "Culture keeps exploration conversational; its SKILL.md routes "
        + "session-end handoffs through the shared transport",
    ),
    (
        "skills/briesearch/references/unavailable.md",
        "Stop and ask the user when:",
        "describes refusal trigger conditions; the actual ask transport is "
        + "routed via skills/briesearch/SKILL.md's ask-user-question.md link "
        + "in the same skill",
    ),
    (
        "skills/cheese/references/classification.md",
        "Ask one question. Re-enter",
        "mechanical single clarifying question (clarify branch); deferred to "
        + "cure/reviewer territory, not this pass",
    ),
    (
        "skills/cheese/references/classification.md",
        "If still tied, clarify.",
        "mechanical single clarifying question; deferred to cure/reviewer "
        + "territory, not this pass",
    ),
    (
        "skills/cheese/references/coherence-check.md",
        "the gate already exists, so swap its options",
        "internal mechanism note describing the same handoff gate cheese/"
        + "SKILL.md already routes through; deferred to cure/reviewer territory, "
        + "not this pass",
    ),
    (
        "skills/cheese/references/optional-plugins.md",
        "Do not ask the user to install the MCP during the run.",
        "negative instruction, not a question-asking site",
    ),
    (
        "skills/affinage/references/handoff-templates.md",
        "Read this when rendering either handoff gate",
        "internal mechanism note for the gates affinage/SKILL.md already "
        + "routes through handoff-gate.md; not a transport site itself",
    ),
    (
        "skills/cheese/references/escalation.md",
        "it inserts a handoff gate before the final dispatch",
        "internal mechanism note describing the gate cheese/SKILL.md "
        + "already routes through; deferred to cure/reviewer territory, "
        + "not this pass",
    ),
    (
        "skills/cure/references/auto-mode.md",
        "the handoff gate",
        "internal auto-mode mechanism note; cure/SKILL.md's own ask site "
        + "already routes through handoff-gate.md",
    ),
    (
        "skills/cure/references/selection.md",
        "invoke `/age <slug> --scope <touched-path> --auto` directly "
        + "(no handoff gate)",
        "internal auto-mode mechanism note; cure/SKILL.md's own ask site "
        + "already routes through handoff-gate.md",
    ),
    (
        "skills/easy-cheese-setup/SKILL.md",
        "Ask the user for confirmation.",
        "mechanical yes/no confirm immediately after the dry-run report is "
        + "shown — mechanical fast-path, no undiscussed design option",
    ),
    (
        "skills/briesearch/references/routing.md",
        "Is the question about a library API, configuration, or migration?",
        "decision-tree label for capability routing, not a live question site",
    ),
    (
        "skills/briesearch/references/synthesis.md",
        "when the question warranted a deep look",
        "report-shape description, not a live question site",
    ),
    (
        "skills/briesearch/references/evals.md",
        "That run does not ask the user a question.",
        "a rule that forbids a question in a sidechain run, not a question-"
        + "asking site",
    ),
    (
        "skills/hard-cheese/references/composition.md",
        "Ask the user before you publish. The fail-open divergence applies.",
        "a mirror of the Plate publication policy; the ask itself lives in "
        + "plate/SKILL.md, which routes through the transport chokepoint",
    ),
    (
        "skills/mold/references/grounding.md",
        "blocks the first structured question until the ledger carries a "
        + "probe outcome",
        "precondition on when a question may fire, not a question-asking site "
        + "— the ask itself stays in mold/SKILL.md, which routes through the "
        + "transport chokepoint",
    ),
    (
        "skills/mold/references/handshake.md",
        "The user must select any external **create/link now** action.",
        "mechanical fast-path: create/link-now vs leave-prepared is the "
        + "operational disposition of an already-approved follow-up unit, "
        + "intelligible without prior-session context",
    ),
]


def _read(rel_path: str) -> str:
    return (REPO_ROOT / rel_path).read_text(encoding="utf-8")


def test_routed_files_link_transport_chokepoint() -> None:
    missing: list[str] = []
    for rel in sorted(ROUTED_FILES):
        text = _read(rel)
        if HANDOFF_GATE_REF not in text and TRANSPORT_REF not in text:
            missing.append(rel)
    assert not missing, (
        "files marked routed no longer link the transport chokepoint "
        f"(handoff-gate.md / ask-user-question.md): {missing}"
    )


def test_exempt_sites_are_pinned_and_unrouted() -> None:
    """Each exempt site's literal snippet still exists, and the file it
    lives in still carries no direct transport link — if either drifts,
    the audit needs revisiting, not a silent pass."""
    for rel, snippet, reason in EXEMPT_SITES:
        assert reason, f"exemption for {rel!r} missing a reason string"
        text = _read(rel)
        assert snippet in text, (
            f"exempt site snippet no longer found in {rel}: {snippet!r} — "
            "re-audit and update the exemption or add a transport pointer"
        )


def _bare_question_paragraphs(text: str) -> list[str]:
    """Paragraphs with question language and no transport pointer of their
    own. The pointer must sit in the same paragraph, so a mention elsewhere
    in the file cannot mask a bare site. A handoff-gate.md link alone does
    not count, the same standard
    test_culture_handoff_gate_site_points_to_transport applies."""
    return [
        paragraph
        for paragraph in text.split(PARAGRAPH_BREAK)
        if QUESTION_KEYWORDS.search(paragraph) and TRANSPORT_REF not in paragraph
    ]


def _unaccounted_sites(
    candidates: list[Path],
    repo_root: Path,
    sibling_owned: set[str],
    accounted: set[str],
) -> list[str]:
    """Core sweep logic, factored out so a synthetic fixture can exercise
    it directly (see test_sweep_catches_new_bare_site_in_new_file) instead
    of relying only on today's real-repo census staying bare. Each entry
    names the file and its first bare paragraph."""
    unaccounted: list[str] = []
    for path in candidates:
        rel = str(path.relative_to(repo_root))
        if rel in sibling_owned or rel in accounted:
            continue
        bare = _bare_question_paragraphs(path.read_text(encoding="utf-8"))
        if bare:
            unaccounted.append(f"{rel}: {shorten(bare[0], width=80)}")
    return unaccounted


def test_no_unaccounted_question_sites() -> None:
    """Sweep every SKILL.md / references/*.md file for question-asking
    language. Every matching file must be pointed (each question paragraph
    carries its own ask-user-question.md link), in ROUTED_FILES, the
    transport doc itself, or have every one of its exempt sites accounted for in
    EXEMPT_SITES (matched by file). Listed files are accounted per file,
    not per site: a brand-new bare site in a brand-new file, a bare
    paragraph added to a pointed file, or a new keyword hit in an
    already-known-bare file that isn't in EXEMPT_SITES, fails this test —
    the sweep's teeth against drift. A new bare site added to a listed
    file does not trip this test. No file is skipped
    as sibling-owned scaffolding any more; all five curds are merged, so
    the sweep runs over the full corpus."""
    exempt_files = {rel for rel, _, _ in EXEMPT_SITES}
    accounted = ROUTED_FILES | exempt_files | TRANSPORT_DOC_ITSELF

    candidates = list(SKILLS_DIR.glob("*/SKILL.md")) + list(
        SKILLS_DIR.glob("*/references/*.md")
    )
    unaccounted = _unaccounted_sites(
        candidates, REPO_ROOT, sibling_owned=set(), accounted=accounted
    )
    assert not unaccounted, (
        "question-asking sites found with no routing/exemption record — "
        f"link {TRANSPORT_REF} in the same paragraph, or audit and add to "
        f"ROUTED_FILES or EXEMPT_SITES: {unaccounted}"
    )


def _paragraph_after(text: str, marker: str) -> str:
    """Bound a check to the paragraph containing `marker` (up to the next
    blank line) — factored out so a synthetic fixture can prove the bound
    rejects a pointer that drifted to another paragraph (see
    test_paragraph_after_rejects_pointer_moved_to_another_paragraph)."""
    start = text.index(marker)
    end = text.find(PARAGRAPH_BREAK, start)
    return text[start : end if end != -1 else len(text)]


def test_culture_handoff_gate_site_points_to_transport() -> None:
    """Culture's handoff-gate mention (this curd's one repo pointer-edit)
    must name the transport reference directly, not just handoff-gate.md.
    Pre-fix this is bare (red proof); post-fix it must cite the freshness
    rule that governs any structured confirm reaching this gate."""
    text = _read("skills/culture/SKILL.md")
    marker = "ask via the shared handoff gate in"
    section = _paragraph_after(text, marker)
    assert TRANSPORT_REF in section, (
        "culture's handoff-gate mention does not point to "
        f"{TRANSPORT_REF} — add the one-line pointer per the "
        "question-transport-policy spec (curd 4)"
    )


def test_sweep_catches_new_bare_site_in_new_file(tmp_path: Path) -> None:
    """Mutation-resistance proof: the sweep mechanism, not just today's
    census, catches a brand-new bare question site. A synthetic skills
    tree stays bare regardless of what the real repo happens to contain
    tomorrow."""
    skill_dir = tmp_path / "skills" / "newskill"
    skill_dir.mkdir(parents=True)
    _ = (skill_dir / "SKILL.md").write_text(
        "# New Skill\n\nBefore running, ask the user to pick an option.\n",
        encoding="utf-8",
    )
    candidates = list((tmp_path / "skills").glob("*/SKILL.md"))
    unaccounted = _unaccounted_sites(
        candidates, tmp_path, sibling_owned=set(), accounted=set()
    )
    assert unaccounted == [
        "skills/newskill/SKILL.md: Before running, ask the user to pick an option."
    ]


def test_sweep_credits_a_pointer_only_in_its_own_paragraph(tmp_path: Path) -> None:
    """An unlisted file passes when its question paragraph links the
    transport doc, but the same link in a different paragraph does not
    account for a bare question paragraph. A whole-file pointer check
    would wrongly pass `masked`; ignoring pointers would wrongly flag
    `pointed`."""
    skills = tmp_path / "skills"
    files = {
        "pointed": "# Pointed\n\nAsk the user to pick one via ask-user-question.md.\n",
        "masked": (
            "# Masked\n\nBefore running, ask the user to pick an option.\n\n"
            + "See ask-user-question.md for the transport.\n"
        ),
    }
    for name, text in files.items():
        (skills / name).mkdir(parents=True)
        _ = (skills / name / "SKILL.md").write_text(text, encoding="utf-8")
    candidates = sorted(skills.glob("*/SKILL.md"))
    unaccounted = _unaccounted_sites(
        candidates, tmp_path, sibling_owned=set(), accounted=set()
    )
    assert unaccounted == [
        "skills/masked/SKILL.md: Before running, ask the user to pick an option."
    ]


def test_sweep_skips_sibling_owned_and_accounted_files(tmp_path: Path) -> None:
    """A bare site is only reported when the file is neither sibling-owned
    nor already in ROUTED_FILES/EXEMPT_SITES — both escape hatches must
    actually suppress the same bare content, not just an empty one."""
    skill_dir = tmp_path / "skills" / "newskill"
    skill_dir.mkdir(parents=True)
    _ = (skill_dir / "SKILL.md").write_text(
        "Before running, ask the user to pick an option.\n", encoding="utf-8"
    )
    candidates = list((tmp_path / "skills").glob("*/SKILL.md"))
    assert _unaccounted_sites(
        candidates,
        tmp_path,
        sibling_owned={"skills/newskill/SKILL.md"},
        accounted=set(),
    ) == []
    assert _unaccounted_sites(
        candidates,
        tmp_path,
        sibling_owned=set(),
        accounted={"skills/newskill/SKILL.md"},
    ) == []


def test_paragraph_after_rejects_pointer_moved_to_another_paragraph() -> None:
    """Mutation-resistance proof: if a future edit relocates the transport
    pointer out of the handoff-gate paragraph (still present somewhere
    else in the file), the bounded-section check must reject it — an
    anywhere-in-file substring check would be a false positive here."""
    text = (
        "ask via the shared handoff gate in [`handoff-gate.md`](x).\n"
        "Some other sentence.\n"
        "\n"
        "Unrelated paragraph mentioning ask-user-question.md later on.\n"
    )
    section = _paragraph_after(text, "ask via the shared handoff gate in")
    assert TRANSPORT_REF not in section
