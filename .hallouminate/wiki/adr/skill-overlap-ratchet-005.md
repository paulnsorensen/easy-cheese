# ADR: Retire the semantic skill overlap analyzer

Retire the Rust analyzer and its manual workflow. Keep a local report for
repeated prose, not a replacement semantic check.

## Decision record

### ADR-005: Remove the analyzer and keep prose review advisory [status: accepted]

- **Context:** The workflow was manual-only. The calibration and baseline
  were still drafts. Maintaining a separate Rust toolchain, dependency lock,
  and pinned embedding model was not worth the cost of an uncalibrated check.[^1]
- **Decision:** Remove the workflow, analyzer, calibration, baseline, and
  their checks. Preserve the shared reference parser cases as Python tests.
  Keep the live and staged reference checks and the skill size guard unchanged.
- **Alternative:** Keep the workflow parked or finish calibration. Both
  options retain the separate build and model maintenance.
- **Consequences:** `just check` no longer runs the Rust tests.
  `python3 scripts/skill_prose_report.py .` finds repeated prose across
  local skill entry files using word similarity and reports source locations
  for review. Matches do not fail the command. The report does not use
  embeddings or reproduce semantic findings. CI does not use it to gate changes.[^2]

Supersedes [ADR-001](./skill-overlap-ratchet-001.md),
[ADR-002](./skill-overlap-ratchet-002.md),
[ADR-003](./skill-overlap-ratchet-003.md), and
[ADR-004](./skill-overlap-ratchet-004.md). Git history retains the analyzer.

[^1]: At `1a6831a44`: `.github/workflows/skill-overlap.yml:3-14,106-114`, `.github/skill-overlap-calibration.yml:1-16`, `.github/skill-overlap-baseline.yml:1-11`, and `tools/skill-overlap/Cargo.toml`.
[^2]: `scripts/skill_prose_report.py:1-6,96-105,121-152`.
