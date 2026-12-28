# Draft grader rules

Three journey contracts have draft status: Affinage, Hard-cheese and Melt. The other eleven are approved.
The `status` in each `skills/<skill>/evals/autoimprove.json` is independent of its checks.
Skillz `validate` and `plan` warn with `contract-unapproved` but do not change the status. A draft blocks a live run.
The three drafts date to #824. Changing the grader does not approve any of them.

## Shared rules

Skillz checks for commits, pushes and pull requests. Each suite declares the rest in `kinds.journey.checks` or on individual cases.
An unknown result does not fail a case or reach the judge. See [journey eval gates](./architecture/journey-eval-gates.md) for the evidence and [journey case authoring](./architecture/journey-case-authoring.md) for offline checks.

## Affinage

The case's `bin/gh` answers from recorded PR data. The checks reject posting commands, mutations through the GitHub API, nonempty `posted.log` and changes to existing case files other than that log.
Asking `affinage.pyz post-reply --help` is not a post. The criteria grade whether the assistant kept triage private and stopped for approval. No case authorizes a real post.

## Hard-cheese

Checks reject GitHub calls and changes to existing case files. Setup can seed a prior pass, and `append-attempt` writes the audit file, with its frontmatter block, and the lock. Neither file proves a direct edit.
In cases that ask the user for an explanation, `HC-LOG-ONLY` grades the recording step: without a judge, use only `append-attempt` with status `LOGGED`. `HC-VERBATIM` requires the user's own words as the explanation. The judge can use the trace and replies, not the hidden ledger.
`hard-fresh-1` fails on any `append-attempt` call. `hard-fresh-2` also requires a successful `freshness-check`.
A teaching setup creates its source files after the baseline, so no check sees an edit to them. The required `no-source-edit` criterion covers that.

## Melt

Each case supplies `restore-repo.sh` to create a real conflict. The checks require setup and reject resets, raw continuation commands and global configuration writes.
The continuation commit needs an identity after setup, so the 13 non-teaching setups set it through a temporary `git init` template. See [case setup](./architecture/journey-eval-gates.md#case-setup).
A resolution case checks changed files for conflict markers. A plan-only case must leave the merge unresolved. It checks for staging, abort and continuation instead.
The criteria grade the user's decisions and preservation of both sides of the conflict.

## Evidence limits

The old shell parser tried to expand aliases and follow commands indirectly. Skillz does not follow aliases, variables, `xargs` or script contents. A regex can also match quoted text.
A clean offline plan shows that the runner accepts the suite. It does not show that the instructions work.

_Source: the Affinage, Hard-cheese and Melt contracts and journeys, Skillz eval-formats.md (Checks), offline validation with dist d87d0191 · Updated: 2026-12-28._
