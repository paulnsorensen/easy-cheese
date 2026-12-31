# /cook — Typed handoff result

Read this file in a fan run, and for a replan or a specification failure.
`SKILL.md` § Handoff slug defines the slug keys.

Write a typed fan result with:

```text
python3 skills/cook/scripts/cook.pyz write-handoff-artifact \
  --slug <slug> --status <status> --phase cook --next age [--base <base>] \
  --artifact <artifact-path> --orientation "<one-line orientation>" \
  --payload-schema https://schemas.easy-cheese.dev/curd-result \
  --grounded <path[#start-end]> \
  --body-file <path to the package report body>
```

Pass `--body-file` to keep the package report in the same file.

For a replan or a specification failure, use `--next mold` with the `https://schemas.easy-cheese.dev/planner-request` payload.
[The pathway](fan-pathway.md) defines each request kind.
These `phase` and `next` values route only the legacy handoff file; the validated `CurdPlan` and normalized `CurdResult` remain the live fan state.
