# Human, agent, and control roles

The person sets "done" and the limits before the work, keeps the decisions that cannot be taken back, and reviews the result by its risk. The agent makes the small decisions, does the work, finds its own problems through a fresh reviewer, and reports evidence. A deterministic control, not a sentence in a prompt, holds each limit that must not break.

This split comes from [Rethinking Claude Code best practices](../sources/rethinking-claude-code-best-practices.md): when the person leaves the loop of a long session, each job that the person did needs a new owner. Easy-cheese already held most of it. The conflicts section below lists where a recorded easy-cheese decision differs. Those decisions stay in force until the owner changes them.

## Who does what at each stage of the pipeline

| Stage | The person | The agent | The deterministic control |
| --- | --- | --- | --- |
| Shape (`/culture`, `/mold`) | Chooses each high-leverage fork. Reads the acceptance checks and the non-goals. | Writes the spec, the checks, and the non-goals. Decides low-leverage points and logs them as `[AGENT-DECIDED]`. | Spec validation refuses a malformed spec; `gated:` status stops the next phase. |
| Build (`/cook`, `/press`, `/pasteurize`) | Nothing for routine steps. Answers a blocker. | Implements, runs the checks, stops when a check looks wrong or a needed thing is not reachable. | Existing tests, type checks, and lint; typed handoffs; caps on Press rounds. |
| Review (`/age`, `/cure`) | Decides held findings: choices, design changes, conflicts. | A fresh reviewer finds problems. The author context fixes them. | The review lock refuses a report after a `coder` started; `findings` renders only the picked ids. |
| Publish (`/plate`, `/affinage`) | Asks for a new PR. Approves public replies, force-pushes, and history rewrites. | Commits, pushes, writes the PR body with the evidence and the risk. | `check-pr-body`, `validate-publication`, and CI. |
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

Each row is open. The recorded decision is in force.

> ⚠️ These conflicts need the owner's decision. This page does not settle them.

| Topic | The post | The recorded decision |
| --- | --- | --- |
| Gates between phases | Do not approve each step. | [Workflow invariants](../workflow-invariants.md) and `handoff-gate.md` say that phases never dispatch the next phase silently; `--auto` skips the gates. The [manifesto](../easy-cheese-manifesto.md) already says that no gate exists between phases, so the two easy-cheese pages also disagree with each other. |
| Tests before code | A person reviews the acceptance tests first, then a deny rule locks them. | [Acceptance demonstration ADR 001](../adr/acceptance-demonstration-press-fold-001.md) retired the RED gate. Cook reports first coverage as an obligation, not a gate. The protection against weakened tests is prose plus the eval gates, not a lock. |
| Low findings | Report at most five nits, and limit the rounds. | `/age` hides low findings by default, but its default selection sends contained lows to `/cure`. The two-Cure-pass cap ends the loop. |
| Repair of a red baseline | Keep the consequential decisions with a person. | [Baseline repair ADR 002](../adr/baseline-repair-pathway-002.md) makes `--auto` the consent to dispatch a repair. `quality-gates.md` then lets that repair open its own PR, while [round r014](../decisions/skill-review-round-r014.md) says that `--open-pr` is never synthesized. |
| What the person must understand | The person reviews what comes out. | The manifesto goes further: the person must understand the change, and `/hard-cheese` can test it. This is compatible, not opposed. |

The measured record agrees with the post on one point. [Leverage is the ceremony axis](../decisions/leverage-is-the-ceremony-axis.md) found that agents follow preconditions every run and numbered steps in about 1% of runs.

## Repository controls measured on 2026-12-22

Read with `gh api` from the `main-protection` ruleset. These are facts, not recommendations.

- A PR is required. Force-push and deletion are blocked. Required checks are pinned by name to GitHub Actions.
- The ruleset requires 0 approvals and does not require resolved threads.
- The admin role can bypass the ruleset at any time.
- The repository has no `CODEOWNERS` file, so no path is marked as riskier than another.
- No page or checklist tells a maintainer to review the skills again when the default model changes.

_Source: [Rethinking Claude Code best practices](../sources/rethinking-claude-code-best-practices.md) (ingest hash fdccaebec6490340), compared with `main` at `7f50609e` and the repository ruleset · Updated: 2026-12-22 · Supersedes: none_
