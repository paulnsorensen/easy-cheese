# Review without sibling skills

Use only the section for a missing reference. The installed Cheese and Cook guides take precedence.

## handback-contract.md

Keep the authoritative `record.revision_id` from phase entry. Pass `--base <base>` to each handoff write over an existing record.
Omit `--base` only when no record exists yet for the slug.
After compaction, resolve again before writing. On `base-revision-required` or `stale-parent`, resolve again, reapply the result, then write.

Return the same preamble the writer saved: `status:`, `next:`, `artifact:`, any optional fields and one line of orientation (see `report-example.md`).
Keep `artifact:` even when empty. It names the prior report consumed, not the new report.
Only `ok` takes no reason. For `needs-context`, supply the missing input to the same phase. Stop on `halt`, `gated` or an unknown status.

## harness-portability.md

Resolve `skills/age/` to the directory containing the loaded `SKILL.md`. Run that archive from the review target's working directory.
Use permitted host tools. Require fresh context, correct tool scope, and synchronous completion.
Wait for each reviewer's result as `fan-out.md` describes.
For GitHub operations prefer the host integration, then `gh`. If neither is available, use local Git and supplied evidence for context. Stop if a required operation is unavailable.
Hand off structured data, not just a slash command. Never act in place of a missing downstream skill.

## agent-resolution.md

Apply `fan-out.md` § Dispatch and shared evidence. Reject known underpowered candidates.
If the host cannot restrict tools, require an explicit no-write instruction and record `permission_enforcement: prompt-only` and `degraded: true`. This cannot replace required isolation.
Preserve rejected attempts and fallback reasons in the report.

## code-intelligence-routing.md

Follow `packet.md` § Evidence tools and fallbacks. Prefer symbol-aware queries for callers and dependencies. Otherwise bound the search to the question and verify matches in context.
State the missing capability and precision loss in the evidence or handoff.

## quality-gates.md

When `baseline:` names a comparison summary, use its classifications. An agent does not classify failures by eye.
An identical failure matches the suite, test ID and signature (whitespace-normalized first message line). Do not halt or flag it again.
Report only new or changed failures. A changed signature counts as new.

## formatting.md

Lead with the claim and its impact. Cite in-scope code and tests inline (`path:line` or a range).
Use Markdown footnotes such as `[^source]` for outside sources, prior reports, specs, commits and PRs.
Put each definition under the artifact's `## References` heading.

## handoff-gate.md

For the `--safe` gate, use `handoff-detail.md` § Selection gate and § Dispatch.
Preserve every option, its effect, the recommendation, free text and Stop. Use a structured question if it fits; otherwise use a numbered list.
Wait for an explicit selection. A non-stop selection starts the action in the current turn.
Honor user limits and dispatch only what the selection lock returns.
