# Stack maintenance

Load this reference for the **stack maintenance** mode. Also load it for any new or
existing pull request whose resolved shape is `stacked_linear` or `diamond_stack`.
Ordinary single pull request work never reads this file.

## Per-layer stack transaction

1. Select the configured provider. Then read its reference.
2. Use the layer boundaries that topology resolved: an explicit choice, the `landing` block, or the clean parts from `topology.md`.
   Partition paths and commits by layer.
   Place shared durable writes on the bottom/common layer or an explicit wiring layer.
   Classify the production implementation decision. Tests, docs, and durable artifacts inherit its layer.
   They inherit the layer when they directly verify or describe the decision.
   Each layer's implementation preserves semantics or alters them, never both.
   Each layer's pull request body follows `ordinary-pr.md` § Body contract, including `## Non-obvious changes` and the stack position line.
   The `Stack:` line is the whole stack map. Do not draw the stack order.
   Check each layer body with `check-pr-body --stack-layer` before the provider creates or edits the PR.
   Put semantics-preserving layers below the semantic changes that depend on their reorganization.
3. Create or adopt provider lineage in the approved bottom-to-top order.
4. Read the spec's `landing.per_layer_green` before publishing any layer.
   `required` (the default) means every layer's quality gate must pass before the
   next layer is published. `tip-only` means only the top layer's gate must pass
   before the chain is submitted; a lower layer's gate failure does not block it.
5. For **each layer**, bottom to top:
   1. Check out its provider-tracked branch.
   2. Run the final writing gate for that layer by `durable-writes.md`, which also collects the `durable_flags:`. Then read every write back.
   3. Run the repository quality gate.
   4. Inspect the layer diff. Then stage only its named paths.
   5. Create a new Conventional Commit without skipping hooks.
   6. Verify the commit's paths and the layer's parent.
6. Inspect or restack the complete chain through the provider.
7. Submit the complete chain after you verify all layers.
8. Read back every PR, base and head pair, and provider stack map.

Never manufacture split boundaries. Never move a shared artifact to a convenient upper layer.
Never submit a partially verified chain.

## Stack provider detection

Resolve metadata through `GIT_DIR="$(git rev-parse --git-dir)"`. Never assume
that the repository metadata directory is the literal `.git` path.

| Provider | Installed | Repository signal | Reference |
| --- | --- | --- | --- |
| Graphite | `gt --version` | `$GIT_DIR/.graphite_repo_config` | [`gt.md`](gt.md) |
| Git Town | `git town --version` | `git-town.main-branch` config or a committed `git-town.toml` trunk | [`git-town.md`](git-town.md) |
| `gh stack` | `gh extension list` contains `github/gh-stack` | `gh api --include "repos/{owner}/{repo}/stacks"` preflight | [`gh-stack.md`](gh-stack.md) |

Use the `stack-tools` report on every invocation. Preserve the provider that already tracks the branch.
When no provider tracks it, use the report's `recommended` provider. State the choice.
A `not-installed` provider with `repository_signal: true` is configured for this repository.
Name the missing executable when you choose another provider or stop.
Only a `gh-stack` status of `not-enabled` (preflight `404`) is a repository enablement requirement.
Other non-`available` statuses are environment failures.
When the preflight is indeterminate, a remote operation's exit code `9` is the fallback enablement signal.
Exit code `4` is a generic GitHub API failure, not an enablement signal.
Stop with setup instructions when no provider is usable after you select stacked.
Take those instructions from [`setup.md`](setup.md).
Do not emulate stacking with plain pushes.

## Existing stacked PR updates

Use `gh pr view --json number,baseRefName,headRefName,url` to detect the PR.
Then inspect the provider metadata. Use the per-layer transaction when the topology is a stack.
Use the provider submission process. Never use a bare single-branch push inside the stack.
An ordinary PR uses the generic transaction and `ordinary-pr.md` instead.

Run a provider-native stack merge in `/plate` only when the user explicitly requests the merge.
Require explicit user authorization for a force-push outside a provider's lease-safe stack flow.
