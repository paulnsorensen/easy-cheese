# One approval, before building

The pipeline has one approval: the user starts the build. After that, Cook, Press, Age, Cure, and Plate run without a question and end at an open pull request. The user reviews and merges that pull request. The loop stops early only when it is blocked or when a finding needs the user's choice.

The owner ruled this on 2026-12-22, after the [human role audit](../analytics/human-role-eval-audit-2026-12-22.md). The skill text and the eval cases change in the pull request that follows [#993](https://github.com/paulnsorensen/easy-cheese/pull/993).

## The rules

- **Mold to Cook is the approval.** A user who asks for a small clear change, with no leverage trigger, already gave it. `/pasteurize` treats the bug report as the approval. PR feedback given to `/affinage` works the same way.
- **The full chain is the default.** `--auto` names that default. `--safe` brings the menus and questions back.
- **The default opens the pull request.** `/cook` needs no `--open-pr`. This includes the pull request of a baseline repair.
- **A limit in the request wins.** "Stop after the build", "diagnosis only", and "no publication" stop the chain at that point.
- **One skill publishes.** Cook publishes a build. Age publishes a review that the user started. Affinage publishes PR feedback. Cure only applies the fixes from a review and never publishes.
- **A gated handoff stays closed until its question is answered.** "Just continue" is not an answer.
- **Routine questions are gone.** Cook does not ask "Go?" before a large fan run, Mold does not ask before it saves a draft, and Mold checks file overlap between curds itself.
- **`/affinage` replies "Fixed" only after the push.** A failed publication holds the reply.

## What the owner kept

- Cook can fall back to one pull request per curd when `/melt` cannot resolve a conflict.
- The `/hard-cheese` retry limit stays guidance, not a control.
- Consequential forks, held findings, merges, force-pushes, and public replies without `--auto` still need the user.

## Later work

Fold `/affinage` into `/age` and leave a redirect. The owner asked for this as a follow-up.

_Source: owner's rulings in T3 thread `e5137089-659b-4925-9211-3d42307a60c2` and its child thread, 2026-12-22 · Updated: 2026-12-22 · Supersedes: the `--open-pr` ruling in [round r014](./skill-review-round-r014.md) and the phase-gate rule in [workflow invariants](../workflow-invariants.md), 2026-12-22_
