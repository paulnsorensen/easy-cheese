# SWE-CI: Evaluating Agent Capabilities in Maintaining Codebases via Continuous Integration

Jialong Chen and co-authors' preprint (Sun Yat-sen University and Alibaba Group, arXiv 2603.03823 v4), last verified 2026-12-20, supports the claim that most coding agents fail to avoid test regressions across long, multi-round continuous-integration maintenance.
Canonical source: [SWE-CI: Evaluating Agent Capabilities in Maintaining Codebases via Continuous Integration](https://arxiv.org/abs/2603.03823)

## SWE-CI benchmark design

SWE-CI is a repository-level benchmark built on the continuous-integration loop. It has 100 tasks. Each task comes from a real repository with a development history of 233 days and 71 consecutive commits on average. Agents solve each task through dozens of rounds of analysis and coding (abstract capture L8). The authors frame the benchmark as a move from one-shot functional correctness to long-term maintainability.

## SWE-CI regression results in long maintenance

The SWE-CI regression results come from the HTML version of v4 (<https://arxiv.org/html/2603.03823v4>, section 4.3).

- A regression is a code change that makes a previously passing test fail. The zero-regression rate is the share of samples with no regression during the whole maintenance process. Most models stay below a zero-regression rate of 0.25. Only the two Claude Opus models exceed 0.5 (HTML capture L141).
- Regression rate rises with iteration count for 12 of 20 models. Regression magnitude falls for 11 of 20 models. The authors only conjecture why: later iterations fall back on trial and error for harder requirements (HTML capture L149).

## How easy-cheese research applies SWE-CI

The SWE-CI result supports a hard regression gate on every round of a repair or optimization loop. Each round re-runs the regression suite, not only the new acceptance check. See [behavioral-acceptance-ears-loops](../research/behavioral-acceptance-ears-loops.md).

## Limits of the SWE-CI evidence

- The paper is a preprint and is not peer reviewed.
- It measures test regressions, not code structure or tangled code.
- The iteration trend is a correlation, not an ablation.
- Every agent runs inside the loop. SWE-CI has no one-pass arm, so it does not show whether loops beat one-pass work. This limit is an inference from the benchmark design (`speculating`).

Used by: [behavioral-acceptance-ears-loops](../research/behavioral-acceptance-ears-loops.md).

_Source: https://arxiv.org/abs/2603.03823 (abstract) and https://arxiv.org/html/2603.03823v4 (results), fetched 2026-12-20 · Updated: 2026-12-20_
