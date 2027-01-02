# Review evidence treats the reviewed tree as untrusted

`/age` collects review evidence with the `easy-cheese-review` package and the `review-evidence` command.
The reviewed tree can hold hostile files.
This page records the choices that keep ast-grep and Git from reading a setting or a file that the tree controls.
Keep each choice when you change the scan.
The package README shows usage. This page gives the reasons.

## Affinage chooses the helpers before checkout

A PR can supply a file with the same name as an installed helper. Affinage resolves each required archive to an absolute path in a trusted installation outside the PR before checkout or the first call, whichever comes first. A missing helper stops the run.

Affinage scores the diff and plans the review. Only Age provides `review-evidence` and `review-instructions`. Affinage uses that evidence inline in the same review. Substituting the Affinage archive for every call would lose both commands.[^affinage]

[^affinage]: `skills/affinage/SKILL.md` (before Phase entry), `skills/affinage/references/flow-details.md` step 6, and the command lists in `src/easy_cheese/skills/affinage/commands.py` and `src/easy_cheese/skills/age/commands.py`.

## ast-grep reads only packaged configuration

`scan` passes `-c <packaged sgconfig.yml>` on every call (`_ast_grep.py`).
An `sgconfig.yml` or a rule file in the scanned tree never takes effect.
A test plants an `sgconfig.yml` in a scanned tree and expects the same hits.
Paths go after `--`, so a path that starts with `-` is not an option.

The import queries follow the same rule.
They live in `queries/imports.yml`, outside `ruleDirs`, and have no review metadata.
They run through `scan --inline-rules` because `ast-grep outline --items imports` 0.51.2 drops a parenthesized multi-line `from x import (...)`.
The `dependencies` and `scope` facts need those imports.

## Git hides no changed line

The `review-evidence` command in `src/easy_cheese/skills/age/review_evidence.py` pins the diff options (`_DIFF_OPTIONS`).

- `--text` prints a hunk for every file. A `-diff` attribute or a NUL byte in the reviewed tree cannot hide a changed line.
- `--no-textconv` keeps hunk line numbers on the lines of the file on disk. A `.gitattributes` file in the reviewed tree cannot pick a textconv driver.
- A changed file with no hunk keeps its hits. The command does not treat "no hunk" as "no change".

This extends the rule in [age-review-lock-invariants](../gotchas/age-review-lock-invariants.md): Git runs repository-configured commands, so every Git call must turn them off.

## Diff text keeps raw bytes

The command reads Git output as bytes and decodes it as UTF-8 with `surrogateescape`.
`hunks_from_diff` ends a line only at a line feed.
A form feed or a lone carriage return inside a changed line cannot end a hunk early.
A caller that reads the diff in text mode turns a lone carriage return into a line break, so the README tells callers to read bytes.

## The base tree comes from raw blobs

The command builds the base tree with `git ls-tree` and one `git cat-file --batch` process.
`cat-file --batch` applies no attribute, so `export-ignore`, `export-subst`, filters, and line-ending conversion change nothing.
A tool that honors those attributes could drop a base file, and the `compat` fact would then see a false removal.
The command writes only regular code files. It skips links and submodules.
It writes each blob to disk before it reads the next one.
The request comes from a temporary file, not a pipe, so Git never waits on a full output pipe while the command still writes the request.

## Missing ast-grep degrades by fact

An owner decision sets the behavior when the `ast-grep` binary is not on `PATH`.
`scan` returns `status: failed:ast-grep-missing` and no hits.
The `tests` fact stays known, because it pairs file names and reads no file.
The `compat`, `dependencies`, and `scope` facts become `unknown` with a reason.
A reviewer then reads the change by hand and does not mistake "not scanned" for "clean".
[review-evidence-file-size-limit](./review-evidence-file-size-limit.md) applies the same rule to a skipped file.

## Known gaps

The package README lists the open gaps: no rule hits for `.tsx` and `.jsx` files, two `outline` omissions, name-based test pairing, and a `failed:exit-101` scan for a non-UTF-8 path name.
The `publish-review` job in `.github/workflows/publish-pypi.yml` publishes the package.

_Source: PR #889 (`easy-cheese-review` package), PR #893 (file size limit), `packages/easy-cheese-review/src/easy_cheese_review/_ast_grep.py`, `src/easy_cheese/skills/age/review_evidence.py`._
