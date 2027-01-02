# Auto mode — complete process

Use this process for `/affinage --auto --stake <floor>`.
Also use it for `--plate`, which adds `--stake medium+`.
`SKILL.md` defines the decisions.
This file defines each step.

- Skip the selection gate.
- Send merge conflicts to `/melt` before `/cure`.
- Stop with `status: halt: merge-conflicts-need-human` when `/melt` cannot resolve them.
- Run the fresh review in standalone mode unless the user passes `--no-age`.
- Include copied `from-age:<dimension>` findings with their dispute sublines intact.
- Expand the severity floor. Include cheap, contained low findings when the floor is `medium+`.
- Exclude disputed findings after expansion, including from an explicit bulk choice. Halt on ambiguous carry or missing hold data.
- Send `/cure --auto --stake <floor>` with the locked eligible `resolved_ids` and `publisher: /affinage` in its `handoff_context`.
- Wait for `/cure` and its `/age --scope --auto` chain to stop. Preserve held findings on return.
- Send terminal `/plate [--hard]` when the working tree has a change or the branch has an unpushed commit.
  First run the write-back in `../../cure/references/post-pr-writeback.md`.
  Do not publish when the user limited the run, such as "do not push".
- Treat a merge conflict that `/melt` resolved as such a change.
- Post replies only after `/plate` publishes the fixes.
- Hold every `Fixed` reply and every thread resolution whose fix is not on the remote, and report the reason. Do not draft a `Fixed` reply for a disputed finding.
- Post replies only for the original graded claims.
- Do not grade findings from `/age --scope` again.
- Post the prepared push-back for each `Reviewer-rejected` claim.
- Post a specific follow-up note for each `Needs-investigation` claim.
- Name the test, prototype, or evidence that can confirm the claim.
- Use `Needs <evidence> to confirm — will follow up with the result.`
- Do not run the investigation in auto mode.
- Resolve each `## Already-addressed` thread without a reply when its fix is on the remote.

Keep the complete cure chain in the parent affinage context.
The parent must retain finding slugs, comment identifiers, tags, and reply text.
A child agent cannot post these replies reliably.

If no eligible finding meets the floor, skip `/cure` and report any holds. `--plate` does not resolve a dispute.
Still publish a merge that `/melt` resolved, by the same rule.
Then post only rejection and investigation replies.
Exit with `status: ok / next: done`.
