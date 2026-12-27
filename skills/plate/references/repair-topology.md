# Repair-worktree topology

The branch name is `worktree-agent-repair-*`. Apply the policy in `topology.md` to any other branch.

The repair handoff must carry `run_branch`. This field names the verified run branch.
Halt at `topology` when `run_branch` is absent. A missing field is not evidence of a deleted branch.

Then run the mechanical file-overlap check.
See [`../../cook/references/quality-gates.md`](../../cook/references/quality-gates.md) § Repair pathway.
Compute the overlap with one command:

```bash
git diff --name-only --find-renames "$(git merge-base <run-branch> <repair-branch>)" <repair-branch>
```

Compare that path set with the same command run for `<run-branch>`. The shared paths are the overlap.
Count the changed lines of each shared path with `git diff --numstat` over the same range.
Count a rename as its changed lines only. Count a binary path as one changed line.
Halt at `topology` when `--numstat` reports `-` for a path that is not binary.

Then select the topology:

- Publish an ordinary independent pull request against `main` when there are no shared paths.
- Verify branch deletion with `git rev-parse --verify <run-branch>` before you use the independent path for a missing run branch.
  Halt at `topology` when the command cannot decide.
- Move shared files onto the run branch at or below the small-repair threshold. Do not publish these files independently.
  Cook owns the harvest command. Run the harvest through `/cook`.
  See [`../../cook/references/quality-gates.md`](../../cook/references/quality-gates.md).
  Resolve `<run-worktree>` from verified Git worktree state. Halt at `topology` when the harvest fails.
- Restack with the repair as the base pull request above the threshold. Use the stack process in `stacks.md`.
