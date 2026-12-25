# Merge conflict resolution

A PR cannot merge when `pr-status` reports `merge.mergeable: CONFLICTING` or `merge.state: DIRTY`.
Send conflicts to `/melt`.
Do not resolve them by hand.
`/melt` runs mergiraf, rerere, and kdiff3.

1. Run `gh pr checkout <pr>`.
2. Run `git merge origin/<base>` to create the local conflicts.
3. Send the conflicts to `/melt`.
4. Show any squash residue remedy from `/melt` without changes.
5. Keep the resolved merge on the local branch.
6. Let `/plate` own any remaining commit and the PR update.

In default and `--auto` modes, run checkout and `/melt` before `/cure`.
`/melt` commits the merge when every conflict and check passes, so the working tree can be clean.
Treat an unpushed merge commit and an uncommitted resolution as publishable changes.
If `/melt` cannot resolve the conflicts, write `status: halt: merge-conflicts-need-human` and stop.
Run terminal `/plate` after `/cure` returns and before any reply posts.
Then run `python3 skills/affinage/scripts/affinage.pyz pr-status` again to confirm that the conflicts are gone.

In `--safe` mode, require approval before checkout and `/melt`.
Include `Resolve merge conflicts` in the cure selection options.
