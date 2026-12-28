# When Skill Libraries Help Coding Agents: Lessons for Practice

Kishanthan Thangarajah and co-authors' arXiv preprint (v1, 2026-12-16)
found that agents could follow a skill library more often without solving
more tasks. Tracking requirements through verification helped in one bug
fixing experiment, at the cost of more tool calls.[^1]
Canonical source: [When Skill Libraries Help Coding Agents: Lessons for Practice](https://arxiv.org/html/2612.26833)

## How often libraries improved task resolution

The skill library study compared three unmodified libraries across three
models, two harnesses and three benchmarks. Only nine of 54 settings
significantly improved task resolution, all on SWE-bench Verified. None
did on SWE-bench Pro or Terminal-bench 2.1. These are counts of settings,
not tasks. The comparison included an instruction to use the library that
the no-library baseline did not receive.[^1]

## What the diagnostics can tell you

The authors used three questions to diagnose a skill library. Did the
agent reach the relevant skill (routing)? Did it follow the procedure
(adherence)? Did verification cover the requirements (scope)? They
observed invocations and failing tests before the first source edit.
They used the number of benchmark grading targets to estimate requirement
breadth, not to measure what the agent actually verified.[^2]

The associations do not establish causes. All configurations that met
the authors' exploratory thresholds for all three conditions came from
one benchmark. The test-first measure captures one step, not all of
test-driven development. The results do not show that test-driven
development fails.[^2]

## What SP-Fix gained and cost on SWE-bench Pro

SP-Fix changed the Superpowers entry skill to identify requirements
before coding and track each through testing and verification. On 283
bug fixes, the authors counted both rescues (only SP-Fix solved the task)
and regressions (only the comparison run solved it). Both net gains were
statistically significant.[^3]

| Comparison with SP-Fix | Rescues | Regressions | Gain in resolution | Median tool calls per task |
| --- | ---: | ---: | ---: | ---: |
| Original Superpowers | 60 | 28 | 11.3 percentage points | 65 to 124 |
| No library | 52 | 26 | 9.2 percentage points | 39 to 124 |

The experiment cannot isolate broader verification from the extra effort.
On SWE-bench Verified the gain over Superpowers was just 0.2 percentage
points. On Terminal-bench it was 9.0. Neither was significant. Four
Terminal-bench runs stopped to ask for approval that could never arrive,
so requirement tracking need not add an approval step.[^3]

## Why stronger routing or test-first adherence can mislead

A cross-reference in a debugging skill raised test-first skill use from
22% to 80% in one library. A stricter instruction increased test-first
adherence in another. Neither change yielded a statistically significant
improvement over its control. These were separate experiments, not a
ranking of interventions.[^4]

## What transfers to easy-cheese

The authors ran each task once per setting and did not test
easy-cheese.[^3] Do not assume the effect size transfers. Use the findings
to choose a [Cook and Press acceptance experiment](../research/behavioral-acceptance-easy-cheese-suggestions.md#verification-scope-for-multi-requirement-bug-fixes),
to design a [local skill experiment](../research/behavioral-acceptance-easy-cheese-suggestions.md#7-skill-experiments-separate-three-claims)
and to [compare paired task outcomes](../skill-optimization-landscape.md#compare-skill-changes-by-task-outcome).

[^1]: Thangarajah et al., sections IV–V and VII.
[^2]: Thangarajah et al., sections III, IV, VI-A and IX.
[^3]: Thangarajah et al., sections VII-B, VII-C and IX.
[^4]: Thangarajah et al., [section VII-A, pp. 7–8, Fig. 6](https://arxiv.org/pdf/2612.26833#page=7).

_Source: https://arxiv.org/html/2612.26833 · Updated: 2026-12-27_
