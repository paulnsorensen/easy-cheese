# Curd count — recommendation driver

After Curdle writes the spec, use this digest to size the Cook offer.
It recommends `/cook` and a wave mode, never a handoff or command.
The decomposer decides the mode. Only finalization supplies ready bound inputs.

## Procedure

Read `path` from the first JSON reply, then read the sizing digest:

```bash
python3 skills/mold/scripts/mold.pyz artifact-path specs <slug>
python3 skills/mold/scripts/mold.pyz curd-count <path> \
  --blast-radius <low|medium|high>
```

Copy the [shape-check](shape-check.md) verdict into `--blast-radius`.
Omit the flag for a skipped or `[?]` verdict.

## Signals counted

| Signal | Source in the spec |
| --- | --- |
| `goals` | Bullets under `## Goals` |
| `quality_gates` | Bullets under `## Quality gates` (also matches `## Acceptance criteria` for legacy specs) — reported, **not** counted |
| `decisions` | Bullets under `## Decisions` (reported but not used in the rule) |

## Decision rule

Only distinct behavioral goals count: `candidate_curds = goals`.
Counting checks as curds inflated estimates for single-file changes (#111).
`recommended_skill` is always `/cook`:

| `candidate_curds` | `blast_radius` | `mode` |
| --- | --- | --- |
| ≥ 2 (`PARALLEL_THRESHOLD`) | any | `parallel` |
| < 2 | `high` | `linear` |
| < 2 | `medium`, `low`, or unknown | `null` |

## Digest shape

```json
{
  "spec_path": "<resolver-owned durable spec path for <slug>>",
  "slug": "<slug>",
  "blast_radius": "high",
  "candidate_curds": 7,
  "signals": {"goals": 7, "quality_gates": 6, "decisions": 3},
  "threshold": 2,
  "decomposable": true,
  "recommended_skill": "/cook",
  "mode": "parallel",
  "rationale": "7 candidate curds >= 2 threshold; parallel fan-out (advisory)"
}
```

## Mold checks independence

Before parallel work, Mold compares the file footprint of each curd's `scope` in the typed `CurdPlan`.
The planner uses Placement's `slice:` and `public interface:` plus shape-check importers;
`## Interface sketches` itself carries no file paths.
Shared or unknown footprints require linear planning, not a question for the user.

## When tilth / Python is unavailable

Without `python3`, count goals and apply the table manually for sizing only.
Never substitute a command for finalization.
