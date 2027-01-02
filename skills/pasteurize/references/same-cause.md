# Other instances of the cause

Read this file in Phase 6, before you write the handoff slug.

Search for other likely instances of the confirmed cause: the same call, pattern, or assumption in other code.
Report each one with its path, its line, and the evidence, and recommend a repair.
The evidence is the code that shows the cause. "The same pattern" is not evidence.
Do not report code that lacks the cause. When you find none, say so and name the search.
Do not change an instance outside the reported bug. That repair is the user's decision.
A diagnosis-only run does this search too.

Put the result in the final report to the user, even when an earlier reply gave it.
Use this form for each instance:

```markdown
- <path:line>: <the code that shows the cause>. Recommended repair: <one line>. Not changed: the repair is your decision.
```

A report that an instance was left alone, without a recommended repair, does not keep this rule.
Also add this line to the body of the handoff slug, after `fix:`:

```markdown
same_cause: <path:line, evidence, and recommended repair of each other likely instance, or "none found: <the search>">
```

Cook reads this line and does not repeat the search.
