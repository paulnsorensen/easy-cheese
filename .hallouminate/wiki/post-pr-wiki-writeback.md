# Post-PR wiki write-back — plan and followups

The pipeline should write rationale to the wiki at two moments, and today only reliably
targets one of them. This page tracks the plan; the full design is the
`post-pr-wiki-writeback` spec (XDG corpus), and the decisions are ADRs
[[adr/post-pr-wiki-writeback-001]] and [[adr/post-pr-wiki-writeback-002]].

## The two write moments

| Moment | Skill | Writes | Status |
|---|---|---|---|
| Design time | mold curdle | design-time ADRs + domain-model merge | exists, being made **reliable** (gate node + read-back verify + completion record) |
| Publication | the skill that publishes: Cook, Age, Affinage, or a direct `/plate` | implementation-time ADRs + domain-model deltas | exists — `skills/cure/references/post-pr-writeback.md` |

The second step runs before the final `/plate` commit, so the wiki change ships in the same
pull request. A direct `/plate` has no caller that ran the step, so it reads the
`durable_flags:` of the Cook and Age reports and records them itself
(`skills/plate/references/durable-writes.md` § Inventory). The step captures what `/cook`
and `/age` learned that curdle could not know.

## Why wiki-ingest, not wiki-curator

`wiki-ingest` (hallouminate plugin) is the portable, product-grade wiki writer.
`wiki-curator` is a personal dotfiles skill and is not portable into consumer repos — see
[[adr/post-pr-wiki-writeback-002]].

## Followups

- **hallouminate#246** — port `wiki-curator`'s authoring-hygiene capabilities
  (external-URL verify, worktree-safe write, `[[wikilink]]` convention) into `wiki-ingest`.
- **Move the trigger onto `/plate`** — done in part (2026-12-24). A direct `/plate` records
  the flags itself. Cook, Age, and Affinage still run the step before they dispatch `/plate`.
