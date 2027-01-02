# Wheypoint resume traps

Wheypoint resolves the record before it looks for a local phase report or a legacy note. A report in another worktree can supply missing bytes, but it cannot choose the record or change where the next phase runs. See [the continuity model](../adr/wheypoint-continuity-kernel-001.md).

## Recover a missing pinned report without switching worktrees

A Wheypoint record can outlive the checkout that wrote its ignored reports. If a pinned `repo:.cheese/…` file is absent locally, the resolver can read it from exactly one registered sibling worktree. The two checkouts must share a Git common directory and project key. Both must ignore the file, and the sibling file must match the recorded digest. An explicit `--workspace-root` disables this search.[^sibling]

A changed or unreadable local file, a broken link, or two matching siblings still block recovery. If Git cannot check the ignore rules for another possible match, the resolver cannot establish uniqueness. Do not copy the report or replace the pin.[^sibling]

Only an authoritative result exposes `recovered_artifacts`. Use its absolute path for reads, keep the original artifact reference, and write the next report in the current checkout. Give `read-handoff-slug` the same `--corpus-root` as phase entry when you override the default. It checks the recovered bytes again before parsing the preamble.[^read]

If no record matches the slug, Wheypoint checks local phase reports before legacy notes. This fallback does not search siblings for an unpinned phase report or override a gated record.[^fallback]

[^sibling]: `src/easy_cheese/shared/wheypoint/resolve.py:244-255,932-1029`; `tests/python/test_wheypoint_phase_rehydration.py:174-199,226-333`.
[^read]: `src/easy_cheese/shared/wheypoint/resolve.py:677-703`; `src/easy_cheese/shared/read_handoff_slug.py:52-63`; `tests/python/test_wheypoint_phase_rehydration.py:200-224,358-408`.
[^fallback]: `src/easy_cheese/shared/wheypoint/resolve.py:274-285,497-522`.

## A checkpoint drops fields Cheese needs

`CheckpointIntent` and `NextAction` (`src/easy_cheese_schemas/wheypoint.py:282-290`, `wheypoint/checkpoint.py:85-107`) store only move, orientation, and artifact. `mode`, `task`, `order`, `baseline`, and durable flags are accepted and discarded, and `projection.py:68-95` does not re-add them. The typed models have no `baseline` field at all, while the legacy string parser hard-rejects one with `LegacyDecodeError`. Any resume feature that needs those fields must extend the typed models first.

## Lineage integrity rests on digests and the base revision

The model layer rejects a later revision with no parent. The r014 cure added a lineage walker that compared `work_id` and `revision_number`. PR #776 (schema 5) removed that walker and the `lint`, `lineage`, and `shape` modules. Integrity now rests on `record_digest`, `revision_digest`, `request_digest`, and the base-revision compare-and-set described below.

## Every write names its read revision

PR #776 removed compaction-proof verification and the `--compacted` flag. The proof protected only sessions that knew they were compacted. Every write to an existing record now names the revision it read: pass `--base <revision_id>` (or `base_revision_id`). A missing base returns `base-revision-required` and a stale base returns `stale-parent`; nothing is written. One exception applies: an identical phase write retried with its original base replays the revision that already landed, and writes nothing (see [handoff-preamble-grammar](../architecture/handoff-preamble-grammar.md)). Stored receipts that hold a compaction record still load. `write-handoff-artifact --base` follows the same rule.

## Promote only after the mirror is durable

`wheypoint/commit.py` runs the durability finalizer before `store.promote` while it holds the record lock (`commit.py:141-180`). Promoting first left a "current" record whose projection claimed `durability: repo-snapshot` after a failed mirror write. Retries are idempotent through a pending ledger keyed by request and revision identity, so an interrupted commit cannot double-append.

## `checkpoint` and `commit` both stay

`checkpoint` is the normal write path with parent binding. `commit` remains for caller-supplied raw deltas. `checkpoint` refuses every legacy key; `resolve` still reads legacy notes.

_Source: r014 skill-review round notes (ingest hash 499c49c7b67d5eb6), verified against `src/easy_cheese/skills/wheypoint/` on 2026-09-04 · Updated: 2026-09-04 · Supersedes: review-time claims that lineage and compaction ordering were unenforced_


## Writer exhaustion needs a non-terminal checkpoint

The September 19, 2026 investigation finds a gap between writer budget handling and authoritative resume.
A compact worker reply is an observation set, not a Wheypoint record.
The parent owns checkpoint persistence because the exhausted worker can no longer run the required commands.
The accepted recovery contract uses one fresh writer after an authoritative resolve returns nonempty `working_context`.[^writer-recovery]

An incomplete Cook must not use the terminal phase writer to advance to Age.
The shared checkpoint kernel preserves the current phase for recovery.
The host carries completed work, remaining work, worktree identity, and the resolved source ranges into the retry.
A missing checkpoint, invalid context, or second exhaustion halts.
The parent must not implement the remainder automatically.[^writer-recovery]

[^writer-recovery]: `src/easy_cheese/shared/workflow.py` (`WriterCheckpoint`, `WriterBudgetExceeded`, `_execute_curd`); `src/easy_cheese/shared/wheypoint/checkpoint.py`; `src/easy_cheese/shared/fanout/phase_decision.py`. Recovery decision: September 19, 2026. Source verification and release status belong to the implementation PR.


The Wheypoint recovery boundary owns checkpoint validation, artifact publication, commit, rollback, and authoritative resolve.
It rejects credential-like intent text before persistence.
A directory advisory lock serializes the record read, idempotency check, publication, and commit.
Identical recovery requires matching intent, recorded digest, and stored artifact bytes.
Cleanup preserves an artifact when a committed record references it or authority cannot be read.[^recovery-publication]

The host validates the first partial result before retry dispatch.
A failed retry retains that immutable result and its original evidence digests.
The retry cannot rehash its own edits as proof of earlier completed work.[^recovery-snapshot]

An explicit repository root controls both default project identity and the checkpoint corpus.
Explicit caller overrides remain authoritative.
Recovery work identifiers include the full remote identity without changing the global project-key format.[^recovery-root]

[^recovery-publication]: src/easy_cheese/shared/wheypoint/recovery.py:161-333; tests/wheypoint/python/test_recovery.py.
Linear and fan Cook share one workflow-owned writer dispatch and bounded recovery operation.
The fan adapter does not own a retry loop. Cure and generic workflows retain their no-retry policy.[^recovery-seam]

[^recovery-snapshot]: src/easy_cheese/shared/workflow.py (`_validate_budget_checkpoint`, `_execute_curd`); tests/schemas/python/test_workflow_thread.py.
[^recovery-seam]: src/easy_cheese/shared/workflow.py (`_dispatch_writer_with_recovery`, `execute_curd_writer`, `_execute_curd`); tests/python/test_cook_execution.py.
[^recovery-root]: src/easy_cheese/shared/write_handoff_artifact.py; src/easy_cheese/shared/wheypoint/resolve.py; src/easy_cheese/shared/workflow.py (`_budget_target_identity`, `_budget_work_id`); tests/python/test_cross_root_continuity.py.

