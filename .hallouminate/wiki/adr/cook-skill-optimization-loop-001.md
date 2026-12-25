# ADR-001 — easy-cheese drives tilth's benchmark as the fitness function

> **Historical record for #728.** The design was accepted at the time but
> did not ship. The owner chose to retire it and preserve the rationale.
> [Skillz owns the optimization workflow](../skill-optimization-landscape.md#owner-rulings-for-autoimprove-runs);
> this record does not set current policy.

**Status:** accepted · **Spec:** `cook-skill-optimization-loop` · **Fork:** F-1

## Context

PR #722 `scripts/agent_lab.py` evolves a skill with GEPA but runs its own
`claude -p` loop over three synthetic tasks. tilth `benchmark/` already
isolates pinned real repos per cell, grades fail-to-pass fix tasks, records
tokens per row, computes paired bootstrap statistics, and gates promotion
(`benchmark/run.py:337-369`, `tasks/base.py:143-186`,
`graduation/evaluate.py:67-113`). It has no way to load a skill into an arm.

## Decision

easy-cheese owns the loop; tilth owns the measurement. `agent_lab` shells out
to `benchmark/run.py` per candidate with a mode registered through a new
`--modes-json` flag; the results JSONL row is the contract and the only score
source. tilth gains additive fields `ModeConfig.plugin_dir` and
`ModeConfig.prompt_mode`, a JSON task source (`tasks/json_tasks.py`), and
`--tasks-json` on `run.py` and `check_task.py`.

## Alternatives

- Move the loop into tilth: one repo, but GEPA and skill build logic land in
  a Rust project's Python harness.
- Grow #722's runner into a second harness: no cross-repo seam, but duplicates
  isolation, parsing, statistics, and graduation already proven in tilth.

## Consequences

- A cross-repo dependency: easy-cheese tests use a fake `run.py`; only the
  spike makes a live call.
- Existing tilth arms keep byte-identical argv because the new fields default
  to `None` and `replace`.
- The skill-injection route under `--setting-sources ""` is undocumented and
  must be proven by the spike curd before the runner exists.
