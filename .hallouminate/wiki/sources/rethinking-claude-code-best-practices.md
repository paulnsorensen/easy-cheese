# Rethinking Claude Code best practices

Lydia Hallie's Anthropic playbook post, published 2026-12-16 and last verified 2026-12-22, supports one claim: when a person steps out of the loop of a long agent session, the model, the harness, or the environment must take over each job that the person did.
Canonical source: [Rethinking Claude Code best practices](https://claude.dev/blog/rethinking-claude-code-best-practices/)

## Who takes over each job of the person in the loop

The Claude Code post maps the old jobs of the person to new owners: "Steering: The model. Approving: Auto mode. Saying no: Your deny rules and the environment. Checking: Your tests, your hooks, CI and a fresh reviewer. Starting sessions: You, or a main session." It then says: "We're still there to start that first one, and to review what comes out."

The reason is scale. With sessions that run for hours, being in the loop "at every step" is "no longer feasible", but "the steering, approving and checking still has to happen".

## What the person does before the work

The Claude Code post puts most of the human effort before the first code change.

- **Say what done means.** Acceptance tests come first: "Before Claude changes any code, we can ask it to write down what 'done' means as acceptance tests." The person reviews them, because they are "a lot shorter to review than the whole change at the end". The agent writes them; the person reads them.
- **Say what is out of scope,** and which tests and files "are off limits, because they decide what passes".
- **Lock the tests.** Commit them, then add an `Edit` deny rule on the folder, "so Claude can't just edit the tests to make them pass". In a cloud session a script can still change them, so run `git diff` on the folder before the merge.
- **Choose tests that are hard to fool.** End-to-end, property, and differential tests. "Unit tests can all pass while the feature is broken."
- **Set the limits once.** Trusted repositories and hosts, deny rules, sandbox, branch rules, and keys with the smallest scope.

## What needs a rule and what the model owns

The Claude Code post uses one question to decide what needs a hard rule: "if Claude gets this wrong once, can you take it back?" Wrong code can be reverted, so the model owns it. Discarded uncommitted work or a key in the transcript cannot, so it needs a rule.

- "A never or always in your CLAUDE.md is still up to the model. So if it really can't be broken, it should be a deny rule, a hook or a CI check."
- A spoken limit such as "don't push until I've seen it" can be lost when the conversation is compacted.
- A Bash deny rule matches only the text of the command. A sandbox limits what the command can reach, but "it isn't a security boundary".

## What the person does during the work

The Claude Code post tells the person not to approve each step. It cites a test with 1,053 paid testers: about 14% of people caught a planted dangerous command, and auto mode blocked 89% of the same commands. The numbers compare who catches a planted command. They do not show how often one occurs.

The person can still keep a chosen decision. The post names a push to the default branch and "a change to production infrastructure". Its example prompt says: "make the small decisions yourself and commit as you go. If you can't reach something you need or a test looks wrong, push what you have and tell me what's blocking you."

## What the person does at the end

The Claude Code post splits a pull request into three jobs. "A fresh agent finds the problems, since it didn't write the code. The agent working on the PR fixes them, since it has the context. Your rules decide if the PR can merge, since you wrote those before that PR existed."

- **People still review by risk.** The post's team uses no person for docs or copy, one person for ordinary product changes, and two for the riskiest changes. The author must not pick the level; `CODEOWNERS` lists the risky paths.
- **Nits have a cap.** "Report five of those at most", because the agent fixes each nit, and that starts another review. One pull request went through more than fifty rounds overnight. Limit the rounds, and review only what changed.
- **The pull request carries the evidence:** how it was tested with the output, the decisions made, the risk, and how to revert it. "Leave the merge to me."
- **CI is the one check that every session meets,** however the session was set up. A Stop hook that gives up after three tries lets failing code through, so the checks run again before the merge.

## What to remove from instructions when the model changes

The Claude Code post says instructions written for an older model "can even work against you", so audit `CLAUDE.md` and skills at each move to a new model. `/doctor prompt-audit` lists candidates and changes nothing by itself.

| Remove | Reason in the post |
| --- | --- |
| Descriptions of the code, such as the folder structure | The agent reads the code, and the description goes out of date |
| "Think hard" or "be thorough" | The effort level sets this |
| `IMPORTANT` and `MUST` in all caps | The model applies them too widely; keep the rule as a normal sentence |
| Step-by-step instructions | The model picks the steps when it knows the goal; "a real procedure, like a release, fits better in a skill" |
| A fix for a mistake from months ago | It was probably a different model |
| Anything a tool can check | A linter or hook does it every time |

A rule that stays gives its reason, because the reason also tells the agent where the rule does not apply.

## Limits of this source

- This is a vendor post about one harness. Deny rules, `autoMode`, the sandbox, and Stop hooks are Claude Code features. Easy-cheese is harness-neutral, so its skills cannot assume them.
- The study numbers come from Anthropic's own test environment.
- The advice to remove step-by-step text is about `CLAUDE.md`. The post says a real procedure belongs in a skill, so it is not evidence against procedural skills.
- The post tells the reader to check each setting against the installed version and the documentation, and to follow the documentation when they disagree.

Used by: [human, agent, and control roles](../architecture/human-agent-control-roles.md).

_Source: <https://claude.dev/blog/rethinking-claude-code-best-practices/>, read in full on 2026-12-22 (ingest hash fdccaebec6490340); cross-checked with the dotfiles wiki page of the same slug at `f876cb27` · Updated: 2026-12-22 · Supersedes: none_
