# Hard-cheese gate contract

Hard-cheese is the explanation-quality gate that runs once, at Plate's final boundary, when the user passed `--hard`. The r014 edge reviews (`edge-mold-hard-cheese.md`, `edge-cure-hard-cheese.md`, `edge-plate-hard-cheese.md`, `edge-affinage-hard-cheese.md`) fixed who invokes it, how the flag travels, and what each outcome means. Why the skill exists at all is in [hard-cheese-retained-001](../adr/hard-cheese-retained-001.md).

## Only Plate invokes it

`/plate --hard` is the only pipeline trigger (`skills/hard-cheese/SKILL.md` § Invocation modes, `skills/plate/SKILL.md` § Hard gate). A user can also run `/hard-cheese` directly. Upstream skills forward `--hard` and never call hard-cheese themselves. A commit-only `/plate --hard` does not run the gate, because it shares nothing.

## `--hard` travels in dispatch text

No payload schema in the phase route table has a field for the flag. Each skill copies `--hard` into the next `/skill` command, or the gate silently never runs. The skill that owns publication sends the final `/plate --hard`: Cook for a build, Age for a review that the user started, and Affinage for pull request feedback (`skills/cheese/references/handoff-gate.md` § One approval, before building). Cure never publishes, except when the user picks **Plate it** in its `--safe` menu.

Cook also records an active `--hard` in the `### Run limits` section of its report. A resumed build reads that section and adds the flag again (`skills/cheese/references/continue-resume.md`). See [handoff-preamble-grammar](./handoff-preamble-grammar.md).

## The one pause in the default chain

The default chain asks for one approval, before the build. `--hard` adds one planned pause, after Plate verifies the final artifacts and before it publishes (`skills/hard-cheese/references/composition.md` § The single puncture point).

## Outcomes and exit status

The outcomes are `PASS`, `FAILED`, `ERROR`, and `LOGGED`. `ERROR` (judge failure or unparsable JSON) prints a warning and returns exit `0`; the gate fails open (`skills/hard-cheese/SKILL.md` § Divergence from the paper). Plate still asks the user before it publishes on `ERROR` (`skills/plate/SKILL.md` § Hard gate). Do not read the exit code as "safe to publish"; the gate status and the publication policy are two contracts.

`FAILED` means that the author used every retry without a passing score. The skill text tells the agent to return a non-zero status, and Plate does not publish (`skills/hard-cheese/SKILL.md` § Flow, step 7; `skills/hard-cheese/references/composition.md` § Plate status matrix). The retry limit and this stop are instructions in the skill text. No command enforces them, and the owner kept the limit that way on 2026-12-22; see [one approval, before building](../decisions/one-gate-before-build.md#what-the-owner-kept).

## Rubric levels

The judge scores on the SOLO taxonomy with the Biggs and Collis mapping: level 3 is Multistructural and level 4 is Relational. Default `passing_score` is 3 (`skills/hard-cheese/references/judge-prompt.md:23-39`). Level 3 identifies the elements of a change; it does not credit causal linkage. The paper's "Relational pass condition" and `score >= 3` name the same operational gate.

## Judge input is untrusted

The diff and the author's explanation reach the judge model as data. The prompt marks them untrusted, rejects embedded instructions before scoring, and the caller validates the returned object independently.

## Freshness binds to a digest

A freshness check that compares only a recorded `HEAD` SHA and score accepts a changed working tree. Compute one digest over `HEAD`, the working diff, the optional specification, and prior evidence, as [age-review-lock-invariants](../gotchas/age-review-lock-invariants.md) does.

## Question targeting ranks branch hunks

`rank-hunks` compares the feature branch with its merge base. It ranks up to three hunks from churn, history, author experience, and risk patterns. The gate shows those regions before the first explanation. It includes every ranked region in the judge's bounded diff summary. A failed judgment anchors at least one Socratic question to a ranked region.[^1]

The source paper and vibecheck do not select question targets. Hard-cheese adds this behavior through [targeting ADR 001](../adr/hard-cheese-question-targeting-001.md), [presentation ADR 002](../adr/hard-cheese-question-targeting-002.md), and [prompt ADR 003](../adr/hard-cheese-question-targeting-003.md).

[^1]: `skills/hard-cheese/SKILL.md:58-93`; `src/easy_cheese/skills/hard_cheese/rank_hunks.py:118-367`

_Source: r014 skill-review round notes (ingest hash 499c49c7b67d5eb6), verified against `skills/hard-cheese/` on 2026-09-18; publication ownership from PR #996 (`e153753d`); retry limit from the owner's ruling of 2026-12-22 · Updated: 2026-12-31_
