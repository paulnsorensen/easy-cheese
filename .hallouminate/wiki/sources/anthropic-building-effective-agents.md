# Building effective agents

Anthropic's engineering article (December 2024), last verified 2026-12-20, supports the claim that an evaluator-optimizer loop fits tasks with clear evaluation criteria and measurable refinement, and needs environment ground truth and stopping conditions.
Canonical source: [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)

## Agents article location and the 2026-12-20 check

The Anthropic agents article now redirects from its `/engineering/` URL to <https://www.anthropic.com/research/building-effective-agents> (2026-12-20 fetch, capture L5). The canonical URL above still resolves, so it stays unchanged. On 2026-12-20 the evaluator-optimizer, ground-truth, and stopping-condition claims below were found again in the new text. The article now opens with a note that much of its tooling landscape has changed since December 2024 (capture L10). Line numbers below cite the 2026-10-17 capture.

## Evaluator-optimizer loop

The Anthropic agents article describes the evaluator-optimizer workflow: "one LLM call generates a response while another provides evaluation and feedback in a loop" (source L104). It is "particularly effective when we have clear evaluation criteria, and when iterative refinement provides measurable value" (L107).

## Ground truth and stopping conditions

The article says agents need "ground truth from the environment at each step (such as tool call results or code execution)" and "stopping conditions (such as a maximum number of iterations)" (L114).

## Limits of the agents-article evidence

The article gives pattern advice. It is not a controlled comparison of loop and one-pass coding workflows.

Used by: [behavioral-acceptance-ears-loops](../research/behavioral-acceptance-ears-loops.md).

_Source: https://www.anthropic.com/engineering/building-effective-agents (redirects to the `/research/` path since at least 2026-12-20) · Updated: 2026-12-20_
