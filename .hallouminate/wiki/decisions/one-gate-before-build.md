# One approval, before building

The user approves the build once, before Cook writes code. By default, Cook runs through Press (for behavior changes), Age, Cure when there are eligible fixes, and Plate without asking about routine steps. A clean run opens or updates a pull request. The user reviews and merges it. Blockers and held decisions stop the run. A limit in the user's request can end it earlier.

The owner ruled this on 2026-12-22 after the [human role audit](../analytics/human-role-eval-audit-2026-12-22.md). PR #996 (`e153753d`) implemented the approved build flow and assigned each kind of work a publication owner. PR #1001 (`51af0ef1`) made a standalone review that fixes nothing leave the remote unchanged by default.

## The rules

- **Select the work, not the artifact.** A request for a fresh standalone fix that passes Cook’s clarity check and fires no leverage trigger is enough. `/pasteurize` treats the bug report as the approval. A request to `/affinage` authorizes work on PR feedback, not automatic public replies by default.
- **The full build chain is the default.** Cook does not need an explicit `--auto`; that flag names the same chain. `--safe` brings the menus back. For standalone Age and Affinage, explicit flags give additional permission, as described below.
- **Approval to build includes permission to open the pull request.** Cook needs no `--open-pr`. This includes the separate PR for a baseline repair unless the user limited publication.
- **A limit in the request wins.** "Stop after the build", "diagnosis only", and "no publication" stop the chain at that point.
- **A gated handoff stays closed until its question is answered.** "Just continue" is not an answer.
- **Routine questions are gone.** Cook does not ask "Go?" before a large fan run, Mold does not ask before it saves a draft, and Mold checks file overlap between curds itself.

## What did the user ask Cook to build?

Decide from the context **at the build request**. A plan states what changes, how to do it and how to check it. Conversation length is not evidence of a plan.[^selection]

- **Settled plan.** “Use tabs instead, keep the rest and /cook it” selects the plan in chat or a validated handoff. Apply the amendment, keep earlier decisions and exclusions, and proceed without replaying the list. Ask only about an unresolved consequential choice or a change outside the request.
- **Discussion without a plan.** Mold plans the curds, recommends one plan and waits for selection. “Hand it to Mold” and answers to design questions do not authorize implementation. Neither does “looks good” by itself. The agent handles routine splits, order and PR grouping unless the user reserves them.

Selection skips a second vote, not the checks. Even a small permissions change needs Mold. For a contextual plan, Mold saves the right tier of spec and checks the final steps. Cook needs successful strict validation for that saved path before changing source or tests. Full or bound work also needs fresh ready inputs with exact coverage. A changed section of a bound plan gets its own follow-up spec and landing so Cook does not dispatch unchanged work again.[^validation]

[^selection]: [Cook entry](../../../skills/cook/SKILL.md#standalone-fast-path) and [Mold execution gate](../../../skills/mold/SKILL.md#execution-gate).
[^validation]: [Tier rules](../../../skills/mold/references/tiers.md), [mini-spec handback](../../../skills/mold/references/mini-spec-mode.md) and [changed sections](../../../skills/mold/references/spec-change.md#offer-cook).

## Who publishes a build or PR feedback?

When publication is authorized and there is work to publish, the owner of the work starts `/plate` once after a clean loop. See `skills/cheese/references/handoff-gate.md:17-24`.

- **Cook publishes a build.** Mold and Pasteurize hand it to Cook. Cook can publish after a clean Age review with no Cure (`skills/cook/references/auto-mode.md:36-40,54-59`).
- **Age publishes a standalone review that the user started.** It can update an open PR after a clean loop that applied a fix. A plain review that fixes nothing leaves local changes and unpushed commits alone, even with an open PR. To publish without an applied fix or to open a new PR, the user must pass `--open-pr` or `--auto`, or choose **Plate it** in the `--safe` menu. With `--safe`, publishing requires approval unless the user already chose **Plate it**. Age does not publish if there is nothing to publish, if the cure is not clean, if eligible findings or holds remain, or if the user limited the run (`skills/age/references/handoff-detail.md:120-142`).
- **Affinage publishes PR feedback.** It passes the fixes or a resolved merge to Plate. It posts a `Fixed` reply only after the fix reaches the remote, and holds the reply if publication fails. It asks before posting replies by default. Only explicit `--auto` or its `--plate` alias skips that reply approval (`skills/affinage/SKILL.md:50-61,125-137`).
- **Cure returns its fixes to its caller and does not publish on its own.** A user who starts Cure with `--safe` can choose **Plate it** to dispatch Plate explicitly (`skills/cure/SKILL.md:191-217`).

## What the owner kept

- Cook can fall back to one pull request per curd when `/melt` cannot resolve a conflict.
- The `/hard-cheese` retry limit stays an instruction in the skill text, with no deterministic control. [Audit item 9](../analytics/human-role-eval-audit-2026-12-22.md#gaps-that-needed-an-owner-decision) reported that nothing enforces the limit: `append-attempt` accepts any number of attempts. The agent recommended leaving it, because a mistake costs little. The owner agreed. The stop at the limit did not change, and it is also an instruction: the skill text tells the agent to set `FAILED` and return a non-zero status, and `/plate --hard` does not publish (`skills/hard-cheese/SKILL.md` § Flow, step 7; `skills/plate/SKILL.md` § Hard gate).
- Consequential forks, held findings, merges, force-pushes, and history rewrites still need the user. Affinage's public replies need approval unless the user explicitly chose `--auto` or its `--plate` alias.

## Later work

Fold `/affinage` into `/age` and leave a redirect. The owner asked for this as a follow-up.

_Source: owner's rulings in T3 thread `e5137089-659b-4925-9211-3d42307a60c2` and its child thread, 2026-12-22 · Updated: 2026-12-31 · Supersedes: the `--open-pr` ruling in [round r014](./skill-review-round-r014.md) and the phase-gate rule in [workflow invariants](../workflow-invariants.md), 2026-12-22_
