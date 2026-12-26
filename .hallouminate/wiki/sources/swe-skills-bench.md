# SWE-Skills-Bench: Do Agent Skills Actually Help in Real-World Software Engineering?

Tingxu Han and co-authors' arXiv preprint (v2, 2026-10-27) found little
average change in the share of checks passed when agents used a single
skill. The same skill could help one agent configuration and add little
to another.[^1]
Canonical source: [SWE-Skills-Bench: Do Agent Skills Actually Help in Real-World Software Engineering?](https://arxiv.org/html/2603.15401)

## What the paired runs measured

SWE-Skills-Bench tested 98 skills on real repositories at fixed revisions.
The authors generated ten synthetic requirements from each skill and its
repository. They ran each requirement under four model and harness
combinations. In each of the 3,920 pairs, the agent started from the same
environment with the skill explicitly invoked or with it absent. This
tests the skill once loaded, not whether the agent would find it.[^2]

The mean fraction of executable checks passed per requirement rose from
76.59% to 76.93% (+0.34 percentage points). This is not the fraction of
tasks solved. The per-skill test averaged each requirement's difference
across configurations, then tested the ten differences for a consistent
direction. Four skills improved results significantly, two made them
worse, and 92 showed no significant directional effect. Ten requirements
can miss an effect; the last group is not evidence of zero benefit or harm.[^1]

## When a procedure helps and a template hurts

The Vitest skill helped Codex with GPT-5.4-mini run tests it otherwise
skipped. Without the skill it installed the missing toolchain on four of
ten requirements. With the skill it did so on all ten. The other three
configurations already did so on nine or ten without help.[^3]

A GitHub Actions workflow template had the opposite effect in one Claude
Code run with Haiku 4.5. The task explicitly required files under `ci/`.
The agent followed the template and put them under `.github/workflows/ci/`
instead. It passed two of 16 checks, down from all 16 without the skill.
This failure in one configuration did not make the skill significantly
harmful overall.[^3]

## What the benchmark leaves open

SWE-Skills-Bench sampled what each skill claimed to do, not the mix of
requests a team receives. A verifier can miss behavior or favor one
implementation.[^4] The study did not test easy-cheese. Use the cases to
choose a missed step and a counterexample for a
[local skill experiment](../research/behavioral-acceptance-easy-cheese-suggestions.md#7-skill-experiments-separate-three-claims).

[^1]: Han et al., sections 3.4 and 4.2, table 2 and finding 1.
[^2]: Han et al., sections 3.1–3.4 and 4.1.
[^3]: Han et al., section 4.2, findings 3–4 and figures 5–6.
[^4]: Han et al., section 5.

_Source: https://arxiv.org/html/2603.15401 · Updated: 2026-12-26_
