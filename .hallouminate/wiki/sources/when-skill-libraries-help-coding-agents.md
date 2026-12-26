# When Skill Libraries Help Coding Agents: Lessons for Practice

Kishanthan Thangarajah, Boyuan Chen, and Ahmed E. Hassan's arXiv preprint
(16 December 2026, v1) reports that tracking requirements through verification
helped Superpowers solve more complex bug fixes. Better compliance with a
testing procedure did not reliably mean more solved tasks.[^1][^3]

Canonical source: [When Skill Libraries Help Coding Agents: Lessons for Practice](https://arxiv.org/pdf/2612.26833)

## What to diagnose in a run

A skill library can fail at three different points. Check the run against
the original request, not just the instructions the agent chose to read.[^2]

- **Routing:** Did the agent reach the relevant skill?
- **Adherence:** Did it actually perform the prescribed check?
- **Scope:** Could those checks distinguish a complete fix from a partial one?

Across three libraries, three models, two harnesses and three benchmarks,
9 of 54 comparisons with no library showed a significant gain. All nine
were on SWE-bench Verified. The authors used the number of grading targets
to estimate task breadth. They did not directly measure which requirements
each check covered. Their exploratory threshold is not a release rule.[^2]

## What changed in SP-Fix

SP-Fix changed Superpowers to identify requirements up front and follow
them through verification. On 283 SWE-bench Pro bugs, it solved 60 tasks
the original missed and lost 28 the original solved. That is a gain of
11.3 percentage points over Superpowers, or 9.2 over no library. Median
tool calls rose from 65 to 124. The study cannot isolate the effect of the
extra work. Gains tended to be larger with more grading targets, but no
individual group passed the adjusted significance test.[^1]

On SWE-bench Verified, SP-Fix gained only 0.2 points over Superpowers.
On Terminal-bench the gain was 9.0 points. Neither difference was
statistically significant. Four Terminal-bench runs stopped to ask for
approval that could never arrive. Tracking requirements need not add
an approval step.[^1]

## Why stronger routing or test-first adherence can mislead

A cross-reference in a debugging skill raised test-first skill use from
22% to 80% in one library. A stricter instruction increased test-first adherence in another.
Neither change yielded a statistically significant improvement over its
control. These were separate experiments, not a ranking of interventions.[^3]

## What transfers to easy-cheese

Easy-cheese was not tested. Each task ran once per setting, and one harness
was undisclosed.[^4] Use the findings to choose a
[Cook and Press acceptance experiment](../research/behavioral-acceptance-easy-cheese-suggestions.md#verification-scope-for-multi-requirement-bug-fixes)
and [compare paired task outcomes](../skill-optimization-landscape.md#compare-skill-changes-by-task-outcome).
Do not assume the effect size transfers.

[^1]: [Paper, §VII.B–C, pp. 8–9, Figs. 7–8](https://arxiv.org/pdf/2612.26833#page=8).
[^2]: [Paper, §§III–VI, pp. 3–7, Figs. 2–5](https://arxiv.org/pdf/2612.26833#page=3).
[^3]: [Paper, §VII.A, pp. 7–8, Fig. 6](https://arxiv.org/pdf/2612.26833#page=7).
[^4]: [Paper, §IX, pp. 9–10](https://arxiv.org/pdf/2612.26833#page=9).

_Source: https://arxiv.org/pdf/2612.26833 · Updated: 2026-12-26_
