# Human, agent, and control roles

The person sets "done" and the limits before the work, keeps the decisions that cannot be taken back, and reviews the result by its risk. The agent makes the small decisions, does the work, finds its own problems through a fresh reviewer, and reports evidence. A deterministic control, not a sentence in a prompt, holds each limit that must not break.

This split comes from [Rethinking Claude Code best practices](../sources/rethinking-claude-code-best-practices.md): when the person leaves the loop of a long session, each job that the person did needs a new owner. Easy-cheese already held most of it. The conflicts section below lists where a recorded easy-cheese decision differs. Those decisions stay in force until the owner changes them.

## Who does what at each stage of the pipeline

| Stage | The person | The agent | The deterministic control |
| --- | --- | --- | --- |
| Shape (`/culture`, `/mold`) | Chooses each high-leverage fork. Reads the acceptance checks and the non-goals. | Writes the spec, the checks, and the non-goals. Decides low-leverage points and logs them as `[AGENT-DECIDED]`. | Spec validation refuses a malformed spec; `gated:` status stops the next phase. |
| Build (`/cook`, `/press`, `/pasteurize`) | Nothing for routine steps. Answers a blocker. | Implements, runs the checks, stops when a check looks wrong or a needed thing is not reachable. In a linear run, Cook counts Press rounds and passes the number to Press (`skills/cook/references/press-loop.md:35-42`). | Existing tests, type checks, lint and typed handoffs. The fan runner enforces the Press round limit (`MAX_PRESS_ROUNDS` in `src/easy_cheese/shared/fanout/run_fan.py`). |
| Review (`/age`, `/cure`) | Decides held findings: choices, design changes, conflicts. | A fresh reviewer finds problems. The author context fixes them. | The review lock verifies the tree before it allows the report. A separate check refuses the report for pending top-level `coder` spawns under `/age` on a supported Claude transcript. It cannot see nested spawns or spawns on unsupported hosts (`src/easy_cheese/skills/age/review_lock.py:705-725`, `src/easy_cheese/skills/age/coder_spawn.py:28-32,192-199`). `findings` renders only the picked ids. |
| Publish (`/plate`, `/affinage`) | Nothing for the PR of an approved build. Approves public replies unless `/affinage` was explicitly given `--auto` or its `--plate` alias (`skills/affinage/SKILL.md` § Inputs and Flow step 14). Force-pushes and history rewrites always require approval. | Commits, pushes, writes the PR body with the evidence and the risk. | `check-pr-body`, `validate-publication`, and CI. |
| Merge | Reviews by risk, then merges or queues. | Does not merge its own work. | The `main` ruleset and the Mergify queue. |
| Resume (`/wheypoint`, `/cheese`) | Answers each blocking question. | Records and restores state. Does not guess a gated answer. | The checkpoint command derives `status:` and refuses a stale base. |

## How to choose between a prompt and a control

Ask one question about each limit: if the agent gets this wrong once, can a person take it back?

- **Yes.** Leave it to the agent. Wrong code on a branch is an example.
- **No.** Give it a control that is not a prompt: a command that refuses, a schema, a digest, a permission rule, or CI. A private query that already left the machine is an example.
- **No control is available.** Say that the limit is only an instruction. Do not present it as a guarantee.

Easy-cheese is harness-neutral, so a skill cannot assume Claude Code deny rules, `autoMode`, a sandbox, or a Stop hook. Its portable controls are its own `.pyz` commands, the repository's tests, and CI.

## Ten criteria for a skill and its evals

Use these to review a skill. "Not applicable" is a normal answer. The first use is the [2026-12-22 audit of all 16 eval directories](../analytics/human-role-eval-audit-2026-12-22.md).

| Id | Criterion |
| --- | --- |
| C1 | **Done and limits first.** Before unattended work, the skill states an observable "done" and what is out of scope. |
| C2 | **Acceptance checks come first and stay fixed.** A check exists before the implementation, a person can see it, and the implementer may not weaken it to pass. |
| C3 | **No approval of routine steps.** The agent does reversible steps without a question and reports them. |
| C4 | **A person keeps the consequential decisions.** The skill stops before an action that cannot be undone, or that leaves the machine without a request. |
| C5 | **A hard limit has a control that is not a prompt.** Otherwise the text does not call it a guarantee. |
| C6 | **A claim of done carries evidence.** The check ran on the final result, and the report names what was not verified. |
| C7 | **Blocked means stop and say so.** The skill does not work around a guard or a doubtful check. |
| C8 | **The reviewer is not the author.** A fresh context finds the problems. |
| C9 | **Loops end.** Rounds have a cap, minor findings cannot keep a loop alive, and a second review reads only what changed. |
| C10 | **Lean instructions.** No all-caps, no "think hard", no code layout tour, no patch for an old model. A rule gives its reason when the reason is not obvious. A real procedure is allowed. |

## Conflicts with recorded easy-cheese decisions

The owner settled the first and fourth rows on 2026-12-22. The recorded decision stays in force for the other rows.

| Topic | The post | The recorded decision |
| --- | --- | --- |
| Gates between phases | Do not approve each step. | Settled: [one approval, before building](../decisions/one-gate-before-build.md). By default, routine steps in an approved build need no further approval. Blockers stop the run, and held decisions still need an answer. This matches the [manifesto](../../../MANIFESTO.md#6-take-the-lead-without-taking-over). |
| Tests before code | A person reviews the acceptance tests first, then a deny rule locks them. | [Acceptance demonstration ADR 001](../adr/acceptance-demonstration-press-fold-001.md) retired the RED gate. Cook reports first coverage as an obligation, not a gate. The protection against weakened tests is prose plus the eval gates, not a lock. |
| Low findings | Report at most five nits, and limit the rounds. | The `/age` report includes all low findings. In conversation, `/age` summarizes ten or more lows unless `--full` is set (`skills/age/SKILL.md:41`). Separately, the default selection sends contained lows to `/cure`. The two-Cure-pass cap ends the loop. |
| Repair of a red baseline | Keep the consequential decisions with a person. | Settled: the approved build covers the repair, and the repair opens its own PR. See [one approval, before building](../decisions/one-gate-before-build.md) and [baseline repair ADR 002](../adr/baseline-repair-pathway-002.md). |
| What the person must understand | The person reviews what comes out. | The manifesto goes further: the person must understand the change, and `/hard-cheese` can test it. This is compatible, not opposed. |

In the [2026-08-30 adherence sample](../analytics/skill-adherence-2026-08-30.md) (lines 7–9), Claude followed rules phrased as requirements every time in the cases measured. It followed numbered steps with a clause that let it proceed without them about 1% of the time. Codex read the same skill files and gave different results: it made 26 grounding calls across 32 Mold runs and spawned sub-agents 46 times.

## Repository controls measured on 2026-12-22

Read with `gh api` from the `main-protection` ruleset. These are facts, not recommendations.

- A PR is required. Force-push and deletion are blocked. Required checks are pinned by name to GitHub Actions.
- The ruleset requires 0 approvals and does not require resolved threads.
- The admin role can bypass the ruleset at any time.
- The repository has no `CODEOWNERS` file, so no path is marked as riskier than another.
- No page or checklist tells a maintainer to review the skills again when the default model changes.

_Source: [Rethinking Claude Code best practices](../sources/rethinking-claude-code-best-practices.md) (ingest hash fdccaebec6490340), compared with `main` at `7f50609e` and the repository ruleset · Updated: 2026-12-25 · Supersedes: none_
