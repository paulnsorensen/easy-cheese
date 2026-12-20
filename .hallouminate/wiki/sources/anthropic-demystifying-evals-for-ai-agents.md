# Demystifying evals for AI agents

Anthropic's engineering article (published 2026-01-09), last verified 2026-12-20, supports the claim that agent evaluation should grade the final environment outcome with bypass-resistant graders, positive and negative cases, a known working reference solution, and isolated repeated trials.
Canonical source: [Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)

## Evals article location and the 2026-12-20 check

The Anthropic evals article now redirects from its `/engineering/` URL to <https://www.anthropic.com/research/demystifying-evals-for-ai-agents> (2026-12-20 fetch, capture L5). The canonical URL above still resolves, so it stays unchanged. On 2026-12-20 the outcome, grader, trial, and saturation claims below were found again in the new text. One maintenance sentence was not; see the conflict note under Repeated trials and eval saturation. Line numbers below cite the 2026-10-17 capture.

## Outcome over transcript

The Anthropic evals article defines the outcome as "the final state in the environment at the end of the trial" (source L35). It says "it's often better to grade what the agent produced, not the path it took" (L258).

## Grader design rules

- "For each task, it's useful to create a reference solution: a known working output that passes all graders" (L245).
- "Test both the cases where a behavior should occur and where it shouldn't" (L247).
- "Each trial should be 'isolated' by starting from a clean environment" (L253).
- "Make your graders resistant to bypasses or hacks" (L265).
- A failed task's transcript shows whether the agent made a mistake or the grader "rejected a valid solution" (L270).

## Repeated trials and eval saturation

The article runs multiple trials because model outputs vary between runs (L32). It separates capability evals ("What can this agent do well?") from regression evals ("Does the agent still handle all the tasks it used to?") (L123-124). "An eval at 100% tracks regressions but provides no signal for improvement" (L274). Evals also need maintenance and "can create false confidence if it doesn't match real usage patterns" (L305-306).

> ⚠️ Conflicts with the 2026-12-20 extraction of the article: the "false confidence" sentence is not in the maintenance step (Step 8) of the new text, and a search of that extraction for "false confidence" and "usage patterns" found no match. The extraction can omit text that the rendered page shows. — needs human resolution. Smallest check: open the article in a browser and search the page for "false confidence". Until then, do not cite this sentence as current.

Used by: [behavioral-acceptance-ears-loops](../research/behavioral-acceptance-ears-loops.md).

_Source: https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents (redirects to the `/research/` path since at least 2026-12-20) · Updated: 2026-12-20_
