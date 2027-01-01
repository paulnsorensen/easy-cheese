# Ingest Log

## Log

- 2026-12-31 · owner-ruling:2026-12-22 · curated · decisions/one-gate-before-build.md, architecture/hard-cheese-gate-contract.md · the `/hard-cheese` retry limit has no deterministic control and still stops publication at `FAILED`; the earlier sentence "guidance, not a control" read as if the limit did not stop.
- 2026-12-25 · offline:pr-571 · curated · adr/skill-overlap-ratchet-005.md, tooling.md · recorded the manual workflow and Rust analyzer retirement; the local repeated-prose report is advisory, and the reference checks stay in place.
- 2026-12-21 · leverage-scale · new-page · analytics/mold-questions-per-run.md · questions per Mold run before the choice scale (median 3, mean 3.43, n=7 Claude runs 2026-10-18 to 2026-12-20), query text, link to issue 978 for the after-count.
- 2026-12-21 · leverage-scale · merged · decisions/leverage-is-the-ceremony-axis.md · the consequential-fork definition now points at the choice scale for Mold and Culture; Open item links the before-count.
- 2026-09-27 · wedge-migration · merged · architecture/pyz-bundling-pipeline.md, architecture/skill-python-bundle-doctrine.md, tooling.md, architecture.md, architecture/bundle-command-dispatch.md, architecture/ultracook-runtime-retirement.md, gotchas/stacked-pr-restack.md · wedge replaces the committed Shiv archives: launcher + lock per skill, assets on the `wedge` release, gates in scripts/runtime_gates.py; pyz-pipeline-contracts ADRs and spec marked superseded
- 2026-07-22 · cook+age:baseline-repair-pathway · merged · adr/baseline-repair-pathway-004.md · dispatch-brief-level override (chain forward with `--auto --open-pr` via prompt instruction, not a SKILL.md edit) added to the Decision bullet.
- 2026-07-22 · cook+age:baseline-repair-pathway · merged · adr/plate-publication-boundary-001.md · new pre-check ahead of New-PR topology policy: a `worktree-agent-repair-*` branch resolves through the repair pathway's mechanical file-overlap check first.


- 2026-07-24 · c46a53ce6c7ef323 · merged · architecture/ultracook-agent-topology.md · ownership moved to /cook fan pathway in PR #316; /ultracook retired in PR #317; topology invariants retained, footnotes recited, Supersedes recorded.
- 2026-07-24 · c46a53ce6c7ef323 · new-page · architecture/age-fanout-router.md · deterministic age router: N∈{1,4,10} + hard overrides, purity/sibling-CLI gotcha, bundle deployment, open effort:low decision.
- 2026-07-24 · c46a53ce6c7ef323 · merged · fanout-engine-entities.md · added The Curd block entity (locked decomposition vocabulary, single producer contract, legacy prompt scope note) + shared disjoint_errors extraction; /ultracook framing corrected to /cook.



- 2026-07-27 · 68af0b0391e6bbd2 · new-page · skill-size-budget.md · Anthropic's published skill limits (hard vs soft), the three load levels, measured anthropics/skills sizes (median 129 lines), this repo's 16-skill audit (6 over the 5k-token budget, 20 nested refs, 6 orphans), and arXiv 2603.29919 F3 on splitting-without-routing.
- 2026-07-27 · 68af0b0391e6bbd2 · new-page · adr/skill-size-ratchet-001.md · gate on estimated tokens not lines; all 16 skills pass 500 lines while 6 fail the 5k-token budget.
- 2026-07-27 · 68af0b0391e6bbd2 · new-page · adr/skill-size-ratchet-002.md · no tokenizer dependency; bytes//4 in stdlib, tiktoken is the wrong tokenizer and count_tokens needs a CI secret.
- 2026-07-27 · 68af0b0391e6bbd2 · new-page · adr/skill-size-ratchet-003.md · grandfathered ratchet over flat cap, mirroring skill-overlap-ratchet-004's reviewed-baseline reasoning.
- 2026-07-27 · 68af0b0391e6bbd2 · merged · architecture.md · Progressive disclosure section gained the three named load levels and their token costs, distinguished from the four-directory file layout; no-auto-discovery and split-without-routing noted.
- 2026-07-27 · 68af0b0391e6bbd2 · conflict-flagged · skill-size-budget.md · skills/cheese/references/skill-authoring.md:32-54 sets an 80-150 line budget that 12 of 16 skills exceed, against Anthropic's 500 lines / 5k tokens — kept both, flagged for human resolution.
- 2026-07-27 · 68af0b0391e6bbd2 · conflict-flagged · skill-size-budget.md · skills/cheese/references/skill-authoring.md:115-117 says references are "one level deep" then "two levels is the maximum depth" — self-contradictory; Anthropic states one level. Flagged for human resolution.



- 2026-07-27 · 68af0b0391e6bbd2 · merged · adr/skill-size-ratchet-001.md · ADR-001a amends the target from Anthropic's 5,000 to this repo's 3,600 tokens (150 lines x measured 95 B/line); provenance of the superseded 80-150 line figure recorded (PR #138, adapted from Pocock's <100-line cap, never measured here, no readers).
- 2026-07-27 · 68af0b0391e6bbd2 · merged · skill-size-budget.md · conflict #1 RESOLVED — repo budget restated in tokens at 3,600, tighter than the platform ceiling; measurement table corrected to body-only figures the gate actually reads (8 of 16 over budget, not 6); Supersedes: the "80-150 lines" budget in skills/cheese/references/skill-authoring.md:32-54 · 2026-07-27.



- 2026-07-28 · 68af0b0391e6bbd2 · merged · adr/cheese-kernel-shared-refs-001.md · ADR-001a records skill-authoring.md leaving skills/cheese/references/ for .agents/skills/skill-authoring/SKILL.md; it entered cheese as an R100 zero-diff passenger of the shared/ batch move (f458a439, PR #242), had 3 inbound links against the kernel's 10-26, and all 3 cited only the Iron Law template that both discipline files already carry inline. Narrows ADR-001's membership by one; does not reverse it. Supersedes: skill-authoring.md's membership in the cheese kernel · 2026-07-28.
- 2026-07-28 · 68af0b0391e6bbd2 · merged · skill-size-budget.md, skill-parity-analysis.md · retargeted every skill-authoring.md path to .agents/skills/skill-authoring/SKILL.md; the remaining nested-reference conflict now cites the section by name rather than a line range, since line numbers shifted with the added frontmatter.



- 2026-07-28 · 68af0b0391e6bbd2 · merged · adr/cheese-kernel-shared-refs-001.md · the .agents/skills/* allowlist trap in ADR-001a's Consequences bit for real: a prior agent renamed .agents/skills/pythonic to python-authoring without adding a `!` line, so the renamed file was gitignored and existed only on local disk while git carried an unstaged deletion of the old path. Recovered (content was byte-identical to HEAD), renamed properly to authoring-python with the frontmatter `name` corrected to match. Every tracked .agents skill dir needs its own `!` line or it is silently untracked.



- 2026-07-28 · 68af0b0391e6bbd2 · merged · adr/skill-size-ratchet-003.md · ADR-003a brings .agents/skills/ into validate_skills.py (narrow dot-filter allowance, frontmatter + size ratchet in scope, reference-topology checks out of scope); validator now reports 18 files; markdownlint globs widened to .agents/**/*.md in justfile and CI. Closes both accepted-cost gaps from cheese-kernel-shared-refs ADR-001a. Nested allowlist 20 to 19 as real cleanup from the skill-authoring unlink.
- 2026-07-28 · 68af0b0391e6bbd2 · merged · log.md · final .agents naming settled: python-authoring (H1 "Authoring Python") and skill-authoring, both with name matching their directory, both now validated and linted.



- 2026-08-02 · wiki-harvest · curated · architecture.md, workflow-invariants.md · corrected stale present-tense framing that listed `/ultracook` as an active pipeline skill. `/ultracook` was retired to a redirect stub (PR #317) with fan-path ownership moved to `/cook` (PR #316): the pipeline-table row and auto-chain prose now attribute the fan pathway and the `cook → press → age → cure → age → cure → age` `--auto` chain to `/cook`, and the stale `skills/cook/SKILL.md:132` citation was corrected to `:134`. Aligns the two foundational pages with architecture/ultracook-agent-topology.md, fanout-engine-entities.md, and this log.
- 2026-08-06 · ea414a8dc98ddb4e · new-page · architecture/workflow-contract-map.md · recovered planner/curdler ownership, distinguished current CurdBlock behavior from target CurdPlan contracts, recorded Cook/Cure and Age/Pasteurize seams as design work, and ordered schema self-consumption before Milknado import.
- 2026-08-08 · wiki-curator:outer-tdd-gates · curated · adr/outer-tdd-gates-001.md, adr/outer-tdd-gates-002.md, adr/outer-tdd-gates-003.md, adr/outer-tdd-gates-004.md, adr/outer-tdd-gates-005.md, domain-model.md · recorded the accepted outer-TDD boundary decisions alongside PR #396: phase-neutral GateReceipt evidence, Cut ownership, Press corrective continuations, Mold Test Contracts, and explicit applicability.

- 2026-08-08 · wiki-curator:wheypoint-continuity-kernel · curated · adr/wheypoint-continuity-kernel-001.md, adr/wheypoint-continuity-kernel-002.md, adr/wheypoint-continuity-kernel-003.md, adr/wheypoint-provenance-schema-001.md, domain-model.md · recovered the continuity-kernel ADR set omitted from implementation PR #384; recorded WheypointRecord as continuity authority, immutable delta/revision semantics, projection-only Markdown, and the dedicated runtime boundary.
- 2026-08-09 · wiki-harvest · curated · domain-model.md · resolved a committed 3-way merge conflict landed by PR #398: `<<<<<<< ours`/`||||||| original`/`=======`/`>>>>>>> theirs` markers were live in the tree around the `## Outside-in RED gating` section. Took the `ours` side (the section PR #396 added); the other two sides carried only a duplicate `_Code_: NEW ENTITY` line. `validate_wiki.py` is structural-only, so it passed the gate green — see tooling.md.
- 2026-08-09 · wiki-harvest · curated · architecture.md, workflow-invariants.md · added `/cut` to the pipeline. PR #396 inserted the outside-in RED phase between mold and cook (`culture → mold → cut → cook → press → age → cure → plate`), and both foundational pages still printed the seven-phase order. Recorded the non-obvious parts: Cut cannot be skipped by starting at `/cook` (cook's GateReceipt preflight invokes it synchronously), and `--auto`'s chain is now receipt-shaped — a closed `not-applicable` receipt skips Press because Press has no contract to attack, not for speed. Noted that culture/age/cure/affinage footers still print the pre-Cut string.
- 2026-08-09 · wiki-harvest · curated · tooling.md, architecture.md · corrected the `.pyz` story. The bundle roster was six skills; it is thirteen plus a fanned-out `common.pyz` (`SKILLS`/`COMMON_CONSUMERS` in `scripts/build_pyz.py`). More importantly, `build-pyz.yml` no longer rebuilds and commits bundles — it runs read-only and *verifies* them via `check_bundles.py` (CRC comparison, since ZIP_DEFLATED output varies by zlib build), so a stale bundle reds the PR instead of self-healing. The `justfile:39` comment still claims the old behavior. Also added the missing `publish-pypi`, `docs-retry`, and `skill-overlap` workflows and the `cargo`-dependent `test-skill-overlap` leg of `just check`.

- 2026-08-23 · 95363c78068f772a · merged · architecture/workflow-contract-map.md · ingested durable orchestration ownership, ingress, review-correlation, and curd-identity details; newer accepted plan and schema decisions supersede conflicting July claims.
- 2026-08-23 · 95363c78068f772a · merged · specs/milknado-executor-recovery.md · preserved append-only checkpoint history and self-contained terminal outcomes under the later locked recovery protocol.
- 2026-08-23 · 95363c78068f772a · skipped-near-duplicate · — · omitted duplicate, superseded, unresolved, and transient handoff/environment material from the tracked July checkpoint.

- 2026-08-24 · mold:enforceable-skill-boundaries · approved · specs/enforceable-skill-boundaries.md, adr/skill-boundary-protocol-001.md, adr/skill-boundary-normalization-002.md, adr/skill-bundle-authority-003.md, adr/legacy-adapter-lifecycle-004.md, domain-model.md, architecture/workflow-contract-map.md · recorded the nine-curd Mold → Cook boundary plan, pointer-last publication, BAML-informed generous writer ingress, strict canonical acceptance, layout-derived one-skill bundles, and exact sunset-bound legacy adapters.


- 2026-08-28 · cd6ee3e392a91bbd · merged · adr/pyz-pipeline-contracts-002.md · marked the unimplemented `just check` and prek bundle-currency proposal superseded; dedicated bundle rebuild and comparison remain authoritative.
- 2026-08-28 · cd6ee3e392a91bbd · merged · adr/pyz-pipeline-contracts-003.md · marked the unimplemented generated source-map and source-banner proposal superseded by the package layout and architecture documentation.
- 2026-08-28 · cd6ee3e392a91bbd · merged · architecture/pyz-bundling-pipeline.md · corrected canonical archive comparison: validate bootstrap members, canonicalize environment and wrapper shebangs, and exclude RECORD only from canonical comparison.
- 2026-08-28 · cd6ee3e392a91bbd · merged · wiki-conventions.md · adopted the Google developer documentation style guide after repository-specific guidance and recorded its core editorial conventions.
- 2026-08-28 · 21598ff6fb766b9f · merged · architecture/pyz-bundling-pipeline.md · incorporated PR #501's static `Command` manifests, lazy direct dispatch, command-local argument contract, stdout/stderr channels, and integer status returns.


- 2026-09-04 · 499c49c7b67d5eb6 · new-page · architecture/handoff-preamble-grammar.md · preamble key set, single-line `baseline:`, `artifact:` meaning, `--body-file` trap, phase-registry gate, findings tag order, dispatch-text-only `--open-pr`/`--hard`, ask-user-question `other:` mapping (source: 117 r014-megamerge `.cheese` notes removed from PR #614).
- 2026-09-04 · 499c49c7b67d5eb6 · new-page · gotchas/age-review-lock-invariants.md · textconv/ext-diff/hooks disabled, whole-tree digest with unborn HEAD, top-level root and O_NOFOLLOW, digest-bound freshness, no pass counter in Age.
- 2026-09-04 · 499c49c7b67d5eb6 · new-page · architecture/publication-gateway-invariants.md · file-only pointers, bounded reads, replay `operation_id`, receipt identity equality, ambiguity-rejecting quote repair, one resolver, POSIX-only durability gap, exact legacy migration; supersedes review-time open-hole claims.
- 2026-09-04 · 499c49c7b67d5eb6 · new-page · decisions/skill-review-round-r014.md · cure-node scope rule, ten settled disagreements, pinned prose strings, release 0.14 spec-format/contract-version/CI policies; supersedes "Relational level 3" and the retired `next: cut` ban.
- 2026-09-04 · 499c49c7b67d5eb6 · new-page · gotchas/wheypoint-resume-traps.md · legacy resolver scope, dropped checkpoint fields, enforced lineage and compaction ordering, promote-after-mirror, checkpoint vs commit; supersedes review-time "unenforced" claims.
- 2026-09-04 · 499c49c7b67d5eb6 · new-page · architecture/hard-cheese-gate-contract.md · Plate-only invocation, dispatch-text `--hard`, ERROR fail-open vs publication policy, SOLO level mapping, untrusted judge input, digest freshness.
- 2026-09-04 · 499c49c7b67d5eb6 · new-page · architecture/briesearch-mold-research-seam.md · 4-6 word slugs enforced, sidechain invocation, URL redaction, resolver-owned spec paths and slug split, publish bypass on Mold's normal path, fabricated grounding rows, single document validator, exact corpus selection.
- 2026-09-04 · 499c49c7b67d5eb6 · merged · architecture/skill-python-bundle-doctrine.md · decorator-only command discovery, check_bundles fix, schemas-as-source compile chain, never hand-edit generated regions, renderer gaps, document_rules regeneration.
- 2026-09-04 · 499c49c7b67d5eb6 · merged · domain-model.md · CureDiagnosisBinding full-plan coverage, PlannerRequest kind rules, three-backend domain-model target.
- 2026-09-04 · 499c49c7b67d5eb6 · merged · workflow-invariants.md · pointer from "Handoff gates between phases" to the preamble-grammar page.
- 2026-09-04 · 499c49c7b67d5eb6 · skipped-near-duplicate · — · handback `status:` vs `halt:` rule, disposition-based routing, and the handoff-gate block structure already live in workflow-invariants.md; per-finding ledgers, commit lists, CI status, and the 897-line skill-review-cure.md status table were transient and dropped.
- 2026-09-04 · 499c49c7b67d5eb6 · retrieval-warning · gotchas/wheypoint-resume-traps.md · exact probe "Wheypoint resume traps" ranks 2 (0.0579) behind architecture/handoff-preamble-grammar.md (0.0584) after one lead revision and one citation revision; all natural probes pass; page kept, no rollback.



- 2026-09-05 · bef0ae510984cffd · new-page · research/language-reviewability-evidence.md · promoted research report: diff size beats language choice (200–400 LOC), Ray et al. overturned by Berger et al., ~15% typed-JS bug catch, memory-safety class elimination, 19% faster defect finding with full-word identifiers, Python/TS/Go tiering, easy-cheese skill touchpoints.

- 2026-09-10 · session-analytics:fan-out · new-page · research/subagent-model-selection-portability.md · per-harness model-selection bindings (Claude Code, Cursor, Copilot, Codex, OMP); Agent Skills spec has no model field; bind `cheap|default|powerful` once in routing-policy.md.
- 2026-09-10 · session-analytics:fan-out · new-page · analytics/fanout-patterns-2026-09-10.md · no parallel fan-out, coder chains are continuations, age absorbs cure (67 coders), reviewer mode gate never fires, taste-test fix-rate parity → `reviewer (taste-test)` and `gate-runner` tier rows; time-ordered attribution gotcha.


- 2026-09-19 · pr-702-forgiving-cli · new-page · architecture/bundle-command-dispatch.md · runtime dispatch of skill archives: top-level help, exact-name and close-match guidance with the `_` alias, the `--json`/`--full`-only hoist rule, the quote-repair rule and its `cli.run` boundary, one argv for the age gate, `LEAVES`, and the generated `bundle_command_index`.

- 2026-09-20 · cdfe10a30b682635 · merged · gotchas/wheypoint-resume-traps.md · PR710 recovery publication ownership, serialized idempotency, immutable first-checkpoint evidence, and explicit-root corpus selection.

- 2026-09-20 · 4a9b7570d7f195e2 · merged · architecture/ultracook-agent-topology.md · replace legacy fan ordering and manifest authority with progress-aware scope identity, OS run locking, completed-observation replay, and contained-low selection.

- 2026-09-20 · 4045ae852414459a · merged · gotchas/age-review-lock-invariants.md · record source/evidence identity separation, narrow late-packet refresh, stable snapshots, and streaming no-follow evidence hashing.


- 2026-09-28 · pr-729-direct-archives-a · merged · architecture/skill-python-bundle-doctrine.md, architecture/pyz-bundling-pipeline.md, tooling.md, architecture.md and deployment references · User-approved A keeps committed per-skill .pyz archives. Wedge is build-time only. Remove proposed loaders, sidecar locks, and first-run downloads. Issue #732 assesses release-only option B separately.


- 2026-09-28 · 274eda970621f14a · merged · architecture/pyz-bundling-pipeline.md, architecture/skill-python-bundle-doctrine.md, tooling.md, red-gate-environment-gotchas.md · PR #729 ownership correction removes the temporary test-archive pipeline and duplicate workflow. Tests execute committed archives after Wedge checks freshness. Focused tests require an explicit rebuild after source changes.



- 2026-10-14 · a0554c4dd929e3f6 · merged · adr/culture-wheypoint-collaboration-001.md · Record the Culture problem-altitude prototype and its existing handoff ownership. Exact and natural retrieval probes return the page at rank 1.


- 2026-10-15 · 5d06dbb1e665716c · merged · adr/culture-wheypoint-collaboration-001.md · Replace explicit altitude selection with user-approved conversational navigation. Frozen identity and natural-language probes return the page at rank 1.



- 2026-10-18 · 6d02516f78fb5bc0 · new-page · research/behavioral-acceptance-ears-loops.md · promoted dotfiles research on behavioral acceptance: EARS plus BDD examples, false-success and known-working controls, test-admission question, acceptance-repair versus optimization loops, constraints as non-compensating gates; visual summary and call manifests under research/artifacts/behavioral-acceptance-ears-loops/. Exact and natural probes rank 1-2.
- 2026-10-18 · 6d02516f78fb5bc0 · new-page · research/behavioral-acceptance-easy-cheese-suggestions.md · seven candidate changes for Mold, Cook, Press, Age, loops, doctrine tests, and skill experiments, grounded at 336258e0; records wiki drift where /cut and GateReceipt still read as live. Exact and natural probes rank 1.
- 2026-10-18 · 6d02516f78fb5bc0 · new-page · sources/index.md and 14 sources/*.md pages · one retrieval-spine page per cited source (EARS, Gherkin, BDD, BDD myths, Google testing and mutation, Hypothesis stateful, Anthropic evals and agents, Self-Refine, holdout reuse, ICLR and TACL self-correction, ArchUnit). Three paper titles verified by fetch on 2026-10-18. All exact-title and central-claim probes in top 3.
- 2026-10-18 · 9014418ab9a8e937 · merged · ideas/minimal-easy-cheese.md · Prepare the manifesto discussion for review: separate assistant proposals, state evidence limits, and add measurable next steps. Publication does not approve a rewrite.
- 2026-10-22 · tenet-reconciliation-rulings · curated · easy-cheese-manifesto.md, ideas/minimal-easy-cheese.md, adr/codex-omp-portability-002.md, adr/deterministic-fanout-sizing-005.md, adr/workflow-contract-milknado-seam-007.md, adr/workflow-contract-milknado-seam-008.md, adr/hard-cheese-retained-002.md, adr/workflow-contract-milknado-seam-006.md · Fold the owner's fork and tension rulings into the canonical manifesto; record forks A, B, C, I, and J as ADRs; mark seam-006 superseded in part; replace measure-first next steps with the ruled change-first order.

- 2026-10-19 · 410a1f3752f7508b · new-page · research/c4-model-evaluation.md · C4 is a good default for static structure; Context + Container suffice for most teams; alternatives table; easy-cheese draws C4 in Mermaid flowchart (diagrams.md, diagram-templates.md).
- 2026-10-19 · 410a1f3752f7508b · new-page · research/c4-models-as-code-tools.md · LikeC4 best-supported OSS alternative; Structurizr now Apache-2.0 with one committer; every tool has a CLI; local render test ranks C4-PlantUML first, Mermaid C4 last.
- 2026-10-19 · 410a1f3752f7508b · new-page · sources/c4-model-site.md, sources/mermaid-c4-diagrams.md, sources/structurizr-export.md, sources/likec4-cli.md · source pages with retrieval spine for the two research pages; all 13 frozen probes passed.


- 2026-10-19 · affinage:pr-838 · curated · research/c4-model-evaluation.md, research/c4-models-as-code-tools.md, sources/*.md · review fixes: linked the workingsoftware.dev source, dropped checkout-local evidence paths, gave source pages topic H1s and the sources index lane prose, split long and passive sentences.



- 2026-11-01 · d80e803c48823793 · merged · adr/mold-review-canvas-008.md · recorded persistent settled/draft EARS requirements, independent fork batches, agent-only prerequisite settlement, and separate phone scroll panes; all frozen retrieval probes rank the ADR first.
- 2026-11-01 · affinage:pr-848 · merged · adr/mold-review-canvas-008.md · phone panes keep usable minimum heights and the page scrolls (screens showed 0-1 px panes at 375x667 under a long goal); drafts list before settled requirements.

- 2026-11-01 · affinage:pr-848 · curated · adr/mold-review-canvas-010.md, adr/mold-review-canvas-008.md, adr/index.md · review fixes: moved the requirements, fork-settlement, and phone-pane decisions into amending ADR 010; made `settled_fork_ids` cumulative; named waiting and dependency-error states in the canvas contract.
- 2026-11-02 · affinage:pr-848 · curated · adr/mold-review-canvas-010.md · the phone shapes minimum now applies to the shape content below the tabs (it measured 106 px at 375x667 and 124 px at 844x390); recomputed test citations.
- 2026-11-02 · cook:issue-849 · curated · adr/mold-review-canvas-010.md · `review publish` returns non-blocking `warnings` for malformed, missing, open-and-settled, and cyclic fork dependencies and for dropped requirement IDs; it warns and does not reject, so ADR 008 stays true and the browser defence stays testable.
- 2026-11-15 · affinage:pr-358 · curated · research/fanout-gating-units-evidence.md, research/schema-grounded-subagent-handoffs.md, architecture/fanout-artifact-format-question.md · promoted the fan-out sizing research and the schema-handoff research from `.cheese/` scratch, and replaced the stale `MIN_CURD_SURFACE`, `MAX_WAVE_SIZE`, and `n=1/2/5` text in the #313 page with ADR-005 links (fork B leaves the #313 disposition at no).
- 2026-11-15 · wiki-harvest · curated · fanout-engine-entities.md, architecture/workflow-contract-map.md · recorded two durable facts from legacy PR #426: the shared Wiring graph algorithm in `wiring_graph.py` (PR #414; four modules import it on main, including `mold/review.py`) and the optional `ReviewRequest.review_kind` field (PR #405). Dropped the Guard contract entry: `src/cut/` was removed in #560 and `src/mold/taste_test.py` no longer exists.
- 2026-11-15 · affinage:pr-872 · curated · architecture/workflow-contract-map.md, fanout-engine-entities.md · `ReviewRequest.review_kind` is readable when a producer sets it, and the current workflow leaves it unset; merged the duplicate Wiring graph paragraph from #831 and cited each importer by path and line.

- 2026-11-15 · 4ff8c4581c96fd93 · merged · architecture/age-fanout-router.md · easy-cheese-schemas 4.0.0: seventeen dimensions (tests, compat, scope, dependencies), subject mapping, `blocker` severity word, `static` evidence kind.
- 2026-11-15 · 4ff8c4581c96fd93 · merged · workflow-invariants.md · /age is now a seventeen-dimension review.
- 2026-11-15 · 4ff8c4581c96fd93 · merged · architecture/ultracook-agent-topology.md · automatic selection and `ReviewDebt` use `blocker`, not `critical`.
- 2026-11-21 · affinage:pr-887 · curated · architecture/age-fanout-router.md · `tests` goes to `spec-tests` and `scope` goes to `altitude`, because the altitude worker gets the whole-change view that the `scope` rubric needs; added line anchors to the 4.0.0 citations.
- 2026-11-21 · affinage:pr-887 · curated · architecture.md · the pipeline table calls `/age` a seventeen-dimension review.
- 2026-11-21 · affinage:pr-887 · curated · ideas/minimal-easy-cheese.md · the Age dimension-count drift is now past tense; 4.0.0 aligned the router wiki and the skill at seventeen.

- 2026-11-22 · wiki-harvest · curated · gotchas/cheese-dir-receipts-block-worktree-cleanup.md, gotchas/index.md, adr/mold-review-canvas-010.md · recorded the #869 receipt-lifecycle gap and the #900 desktop-scroll defect that contradicts the ADR 010 scroll rule.
- 2026-11-29 · wiki-harvest · curated · architecture/review-evidence-untrusted-tree.md, architecture/index.md · recorded why the `easy-cheese-review` scan uses packaged ast-grep config, pinned Git diff options, raw-blob base extraction, and per-fact degradation without ast-grep (PR #889).

- 2026-12-12 · dde9e4221e4af2b3 · merged · easy-cheese-manifesto.md · Added tenet 13, Teach through decisions. Explain meaningful choices without turning a request for less detail into permission to decide.

- 2026-12-18 · 57d4ecdcbcbf88ad · merged · architecture/journey-eval-gates.md · Corrected how Age and Plate set Git identity and keep the Plate hook active with read-only home configuration.

- 2026-12-18 · 396e65a9aea3581a · merged · architecture/journey-eval-gates.md · Documented how to check the chain suite text budget in a fresh release tree without counting Wedge build files.


- 2026-12-20 · 6d421b1038840498 · merged · research/behavioral-acceptance-ears-loops.md · 2026-12-20 refresh: conclusions stand. Loops section adds SWE-CI (most of 20 models below a 0.25 zero-regression rate; regression rate rises with iterations for 12) as support for hard regression gates; no one-pass arm, so loops versus one-pass stays open. EARS section adds Kiro (EARS requirements to property-based tests) and Spec Kit (Given/When/Then beside System MUST); no vendor maps EARS to Gherkin, so the mapping stays an adaptation. New open-questions section and refresh provenance. Natural probe R3 ranked 4 until one section-opening revision; it now ranks 1.
- 2026-12-20 · 6d421b1038840498 · new-page · sources/swe-ci-continuous-integration-benchmark.md · SWE-CI preprint (arXiv 2603.03823 v4): 100 tasks, about 233 days and 71 commits of history, dozens of CI rounds; zero-regression rate below 0.25 for most models; no one-pass arm (speculating, from the design).
- 2026-12-20 · 6d421b1038840498 · new-page · sources/kiro-feature-specs.md · Kiro writes requirements.md in EARS (WHEN ... THE SYSTEM SHALL ...) and calls each requirement translatable into test cases; page shows only the WHEN pattern.
- 2026-12-20 · 6d421b1038840498 · new-page · sources/kiro-correctness-property-based-tests.md · Kiro extracts properties from EARS requirements and generates property-based tests, IDE only, evidence of correctness rather than proof.
- 2026-12-20 · 6d421b1038840498 · new-page · sources/spec-kit-spec-template.md · Spec Kit template pairs Given/When/Then acceptance scenarios with System MUST requirements and NEEDS CLARIFICATION markers. Canonical URL is the GitHub API html_url; the report's manifest URL lacks the blob/main path.
- 2026-12-20 · 6d421b1038840498 · merged · sources/anthropic-demystifying-evals-for-ai-agents.md · article now redirects to the /research/ URL; canonical /engineering/ URL kept because it still resolves; outcome, grader, trial, and saturation claims found again.
- 2026-12-20 · 6d421b1038840498 · conflict-flagged · sources/anthropic-demystifying-evals-for-ai-agents.md · the quoted sentence "can create false confidence if it doesn't match real usage patterns" is absent from the 2026-12-20 extraction (Step 8); kept and marked inline; needs a browser check of the rendered page.
- 2026-12-20 · 6d421b1038840498 · merged · sources/anthropic-building-effective-agents.md · article now redirects to the /research/ URL; canonical URL kept; evaluator-optimizer, ground-truth, and stopping-condition claims unchanged.
- 2026-12-20 · 6d421b1038840498 · overwritten · sources/hypothesis-stateful-tests.md · documentation version 6.170.1 superseded by 6.177.1; all four quotes found again.
- 2026-12-20 · 6d421b1038840498 · merged · sources/cucumber-gherkin-reference.md, sources/cucumber-behaviour-driven-development.md, sources/cucumber-myths-about-bdd.md, sources/archunit-use-cases.md, sources/ears-easy-approach-to-requirements-syntax.md · re-verified unchanged against 2026-12-20 raw text; last-verified and Updated dates only; EARS checked against the author's guide at alistairmavin.com/ears.
- 2026-12-20 · 6d421b1038840498 · merged · research/behavioral-acceptance-easy-cheese-suggestions.md · adoption status from git log and git blame at a2dd965d: suggestion 1 in part by #786 and #892, suggestions 2 and 3 in part by #787, suggestion 4's admission question in part by #866 (in Press and Cook, not Age); suggestions 5 to 7 stay candidates. Replaces "None of these is adopted".
- 2026-12-20 · 6d421b1038840498 · ingested · — · 20 claims: 16 written, 4 skipped as outside the requested deltas (CodeHealth token cost, TDD-Agent refinement, Gherkin v43 releases, METR listing). 29 frozen probes pass, 23 at rank 1.
- 2026-12-20 · — · findability-measure · — · 22/22

- 2026-12-24 · cook:one-gate-followups · curated · architecture/hard-cheese-gate-contract.md, adr/plate-publication-boundary-001.md, architecture/handoff-preamble-grammar.md, workflow-invariants.md, post-pr-wiki-writeback.md · one approval before the build and one publisher per loop (PR #996); a plain `/age` that fixed nothing does not publish; a direct `/plate` records `durable_flags:` itself.


- 2026-12-22 · fdccaebec6490340 · new-page · sources/rethinking-claude-code-best-practices.md · Anthropic post (2026-12-16): each job of the person in the loop needs a new owner; tests first and locked, deny rules for what cannot be taken back, risk-tiered review, capped nits.
- 2026-12-22 · fdccaebec6490340 · new-page · architecture/human-agent-control-roles.md · who does what per pipeline stage, ten criteria for skills and evals, five open conflicts with recorded decisions, measured repository controls.
- 2026-12-22 · fdccaebec6490340 · new-page · analytics/human-role-eval-audit-2026-12-22.md · 16 eval directories against ten criteria at 7f50609e: 44 meet, 82 partial, 8 silent, 4 contradict, 22 not applicable.
- 2026-12-22 · fdccaebec6490340 · merged · decisions/leverage-is-the-ceremony-axis.md · the post sorts by reversibility, which is narrower than the leverage table; the decision is unchanged.
- 2026-12-22 · fdccaebec6490340 · conflict-flagged · research/behavioral-acceptance-easy-cheese-suggestions.md · the post locks human-reviewed tests; acceptance-demonstration-press-fold-001 retired the RED gate and stays in force.
- 2026-12-22 · fdccaebec6490340 · conflict-flagged · workflow-invariants.md · "never dispatch the next phase silently" against the manifesto's "no gate between phases" and the post; owner decision needed.
- 2026-12-22 · fdccaebec6490340 · ingested · — · 6 claims
- 2026-12-22 · — · findability-measure · — · 23/23
- 2026-12-22 · — · new-page · decisions/one-gate-before-build.md · owner rulings on the nine audit decisions; updated r014, workflow-invariants, manifesto, handoff grammar, roles, audit, baseline-repair ADR 004, and post-PR write-back pages

- 2026-12-25 · 5a7006910110303c · merged · analytics/human-role-eval-audit-2026-12-22.md · separate four pending cases from partial proof and qualify Python citations at 7f50609e.
- 2026-12-25 · 5a7006910110303c · merged · architecture/human-agent-control-roles.md · distinguish runner and transcript checks from instructions, and qualify the reply, low finding and adherence claims.
- 2026-12-25 · 5a7006910110303c · merged · decisions/one-gate-before-build.md · record the publication rules implemented in #996 and #1001.

- 2026-12-19 · journey-eval-docs · curated · architecture/journey-eval-gates.md, easy-cheese-manifesto.md · back-fill for #918: the gates page gained the Chain suites section with the run records of 2026-12-13 and 2026-12-14, and the manifesto gained the rulings rows "Mold entry" and "Culture exits".
- 2026-12-19 · journey-eval-docs · curated · architecture.md, easy-cheese-manifesto.md, workflow-invariants.md · back-fill for #920: the Culture and Mold roles state the new routing, and the two rulings rows name their skill text.
- 2026-12-19 · journey-eval-docs · curated · architecture/journey-eval-gates.md · back-fill for #932: all five chain suites replace the single-skill gate and rubric with the chain gate and one shared rubric.
- 2026-12-20 · journey-eval-docs · curated · easy-cheese-manifesto.md · back-fill for #964: Hard-cheese is opt-in in tenet 5, tenet 13 allows an offered quiz, and the rulings table gained the "Quizzes" row.

- 2026-12-21 · journey-eval-docs · curated · architecture/journey-eval-gates.md · measured gate sizes (plate is largest after #991), the indentation shortening for affinage, hard-cheese, and melt, the draft state of three contracts, the criteria check that needs `--draft` (skillz #694 is closed), the chain gate split into rules with the failed-read rule (#954) and the Cure load and granted selection lock rule for Age (#937 and #989), the staging refusals (#923), the Melt restore-script rule (#959), the corrected Hard-cheese `ERROR` rule, and the bound on the judge trace (skillz #689).
- 2026-12-21 · journey-eval-docs · new-page · architecture/journey-case-authoring.md · how to write a journey case, add a passing and a failing example, run the offline checks, and stay under the size limit.
- 2026-12-21 · journey-eval-docs · new-page · chain-suite-run-history.md · the dated chain run records moved from the gates page, the hand edits of #920, and the offline checks of #923 to #954; no live chain run is recorded after 2026-12-14.
- 2026-12-21 · journey-eval-docs · new-page · age-selection-recheck.md · how the Age pick reaches Cure and the second review (#936), and how the chain gate and the observer check it (#937).
- 2026-12-21 · journey-eval-docs · new-page · draft-grader-rules.md · the gate rules of the three draft contracts after #958 and #959.
- 2026-12-21 · journey-eval-docs · new-page · gotchas/mold-review-sketch-load-order.md · the Mold review editor mounts only after the working copy loads (#957), and the tests hold the request to prove the order (#930).

- 2026-12-25 · journey-eval-docs · curated · architecture/journey-eval-gates.md, architecture/journey-case-authoring.md, draft-grader-rules.md · checked gate sizes and example coverage on main after #987, #988, #990, and #991; no gate, example, or contract changes.

- 2026-12-26 · 3cdbdb81dbf981b4 · new-page · sources/when-skill-libraries-help-coding-agents.md · Thangarajah et al. (arXiv:2612.26833) on when skill libraries help, the SP-Fix results, and the cost of broader verification.
- 2026-12-26 · 3cdbdb81dbf981b4 · merged · skill-optimization-landscape.md · Compare skill versions on the same tasks. Count gains, losses and cost separately from routing and adherence.
- 2026-12-26 · 3cdbdb81dbf981b4 · merged · research/behavioral-acceptance-easy-cheese-suggestions.md · Propose checking each requirement in Cook and targeting the weakest claim in Press. A partial discount fix passed the recorded checks.

- 2026-12-26 · c4db1b51e9b64d33 · new-page · sources/swe-skills-bench.md · Han et al. v2: paired checks for 98 individual skills, missing procedures and interference from templates.

- 2026-12-26 · 5f3600c09457f0ff · new-page · sources/when-skill-libraries-help-coding-agents.md · Thangarajah et al. v1: outcomes in 54 library settings, limits of workflow diagnostics and the gains, regressions and effort of SP-Fix.

- 2026-12-26 · c4db1b51e9b64d33 · merged · research/behavioral-acceptance-easy-cheese-suggestions.md · Suggestion 7: identify a repeated unaided failure and compare the same tasks with and without a skill.

- 2026-12-26 · 5f3600c09457f0ff · merged · research/behavioral-acceptance-easy-cheese-suggestions.md · Suggestion 7: compare rescues, regressions and effort, not adherence alone. All 13 frozen probes passed across the three pages.

- 2026-12-27 · pr-985 · merged · architecture/journey-eval-gates.md · a live Claude trace holds no user turns, a `result` event ends each turn, and a loaded skill body is synthetic user text; the cheese gate size after #985.

- 2026-12-26 · cheese-same-turn-dispatch · curated · architecture/journey-eval-gates.md, easy-cheese-manifesto.md, age-selection-recheck.md · the owner ruled that Cheese announces a route and starts it in the same turn; the chain gate checks this with `announced-not-dispatched` and `dispatched-unannounced`. No live run.

- 2026-12-27 · 6aa0545bfd8341fb · merged · architecture/journey-case-authoring.md · Keep journey cases and table rows. Check format and preview the split offline.
- 2026-12-27 · 6aa0545bfd8341fb · merged · architecture/journey-eval-gates.md · Distinguish grader unit tests from live skill runs and record the staged text limit.
- 2026-12-27 · 6aa0545bfd8341fb · merged · draft-grader-rules.md · Keep the draft case counts and separate offline checks from approval.
- 2026-12-27 · 6aa0545bfd8341fb · new-page · decisions/live-runs-test-skill-instructions.md · Only live runs test instructions. This supersedes the example rule in #1005.

- 2026-12-27 · PR #1027 · clarified · decisions/live-runs-test-skill-instructions.md · Static checks verify required wording. Only live runs show whether an agent follows it. Aligned the case and grader guides.

- 2026-12-27 · declared-journey-checks · curated · architecture/journey-eval-gates.md, architecture/journey-case-authoring.md, draft-grader-rules.md, decisions/live-runs-test-skill-instructions.md, age-selection-recheck.md, gotchas/age-review-lock-invariants.md, chain-suite-run-history.md · Replaced inline graders with Skillz checks and case criteria. Recorded what an unknown result and a staged chain can prove.

- 2026-12-27 · declared-journey-checks · written-with-retrieval-warning · decisions/live-runs-test-skill-instructions.md · The title ranked first. “Why not write fake transcripts?” ranked the decision fourth, after the case authoring, eval gates and verification conditions pages.

- 2026-12-27 · remove-ultracook-stub · curated · architecture/ultracook-runtime-retirement.md · the `skills/ultracook/` stub directory is removed; the seven fan-out references moved to `skills/cook/references/`; `/cheese` owns the `/ultracook` redirect; runtime names and `_RETIRED_REDIRECT_SKILLS` are unchanged.

- 2026-12-27 · c45b79bca5fe703d · merged · architecture/journey-eval-gates.md · Choose families and the split seed before seeing scores. Use fresh cases for independent confirmation.
- 2026-12-27 · c45b79bca5fe703d · merged · architecture/journey-case-authoring.md · Distinguish holdout capacity from the planned split. Document the chain ID prefix and behavior rows.
- 2026-12-27 · c45b79bca5fe703d · skipped-near-duplicate · architecture/journey-eval-gates.md · The checks and criteria sections already explain what offline checks cannot prove.
- 2026-12-28 · pr-1035-review · corrected · architecture/journey-case-authoring.md · A chain criterion can contain `SHALL` only once, even inside backticks. Each chain case ID in the `Cases` column needs backticks.
- 2026-12-28 · wedge-bump-651df090 · merged · architecture/pyz-bundling-pipeline.md, architecture/skill-python-bundle-doctrine.md, architecture/bundle-command-dispatch.md · Wedge archives run from the ZIP and extract nothing; the `bytecode` setting, its size and startup numbers, the open decision in #1045, and the `uv` pin in `tools/wedge` are recorded.

- 2026-12-29 · ea4f861a1c671df3 · merged · architecture/age-fanout-router.md · age-review-plan.v4 separates review coverage from budgeted worker starts and reuses only completed clean checks with matching inputs.

- 2026-12-29 · e8c02c1c4e6af382 · merged · architecture/age-fanout-router.md · Distinguish grading prompts from binding checks. Report open questions without treating them as verified or reusable.
- 2026-12-29 · d102c8ede7c9075b · merged · architecture/journey-eval-gates.md · Distinguish the Age review command grader from journey judging. A sibling context site cannot earn credit for the changed code.

- 2026-12-31 · df00e45b4347b642 · merged · research/behavioral-acceptance-easy-cheese-suggestions.md · #1020 puts an independent oracle and a detection check in the `Proof:` block. Narrowed: the block is an instruction, no validator rejects a spec without it, and "when that is cheap to do" stays in `tdd-loop.md:11`.
- 2026-12-31 · df00e45b4347b642 · merged · research/behavioral-acceptance-easy-cheese-suggestions.md · suggestion 5 adopted in part by #1009: Cook runs project tests after Press and cleanup, for behavior work. Narrowed: no rule requires the full regression suite in each round inside the loop.
- 2026-12-31 · df00e45b4347b642 · merged · research/behavioral-acceptance-easy-cheese-suggestions.md · #1026 moved the Age `assertions` triggers to `dimension-assertions.md` without a change to them; open PR #1056 adds one rule there.
- 2026-12-31 · df00e45b4347b642 · merged · research/behavioral-acceptance-easy-cheese-suggestions.md · suggestion 7 adopted in part by #1024 (`compare_skill_runs.py`). Corrected: no recorded comparison covers a whole skill, but one spot check covers a single step (`architecture/journey-eval-gates.md`).
- 2026-12-31 · df00e45b4347b642 · merged · research/behavioral-acceptance-easy-cheese-suggestions.md · user decisions: #1072, #1073, and #1074 proposed without a `/mold` session; the lock on the acceptance check waits for a `/mold` decision.
- 2026-12-31 · df00e45b4347b642 · merged · research/behavioral-acceptance-easy-cheese-suggestions.md · the four claims that the 2026-12-20 refresh omitted stay out. Made precise: the METR listing showed no new developer productivity study.
- 2026-12-31 · df00e45b4347b642 · retrieval-warning · research/behavioral-acceptance-easy-cheese-suggestions.md · "Which PR adds a real boundary risk flag to Cook?" ranks 4 before and after one section-opening revision (required: top 3). The top three are adr/plate-publication-boundary-001.md, adr/hallouminate-wiring-stack-002.md, and adr/plate-publication-boundary-002.md. The other five frozen probes pass.
- 2026-12-31 · df00e45b4347b642 · ingested · — · 6 claims
