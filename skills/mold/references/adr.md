# ADRs — durable design rationale

Mold records the non-obvious decisions of a session as Architecture Decision
Records (ADRs). The approved spec and its ADRs are **durable** project records:
the spec keeps the implementation contract, while ADRs preserve the rationale a
future session would otherwise re-derive. Write them at Curdle, after the coherence
self-check, in phase one's local atomic write.

## What earns an ADR

One ADR per decision a future reader would otherwise have to reverse-engineer:

- a chosen approach over a real alternative (the trade-off, not the obvious pick);
- a constraint discovered mid-dialogue (a Prototype Cycle answer that changed the
  design; a `[CONFLICT]` the codebase forced);
- anything tagged a Decision in the spec that has a substantive rationale.

Do **not** write an ADR for a forced move with no alternative, or for a detail the
spec body already states plainly.

## Decision ledger

Mold's per-round decision ledger (`Goal / Lead / Decided / Asking / [AGENT-DECIDED]`, see
`../SKILL.md` § Rules and `decision-ledger.md` for the EARS line shapes) persists **here at curdle**: each consequential decision
(a question at the setting in force, per [the choice scale](../../cheese/references/leverage-scale.md)) earns an ADR — it is exactly the kind of decision a future reader would
otherwise reverse-engineer. `[AGENT-DECIDED]` calls ride the spec's one-line
row in the choices table (`curdle.md` § Spec template) with their vetoable alternative,
never a full ADR; the ledger keeps no separate file (ADR-004).

## Resolution — where ADRs land (portable, never hardcoded)

Mold runs in arbitrary repos. The corpus is resolved **dynamically at curdle**,
never hardcoded — there is no `easy-cheese:wiki` baked into a runtime path.

```pseudocode
adr_target():
  # 1. Probe for a hallouminate wiki at the CONSUMER's root repo.
  #    Shape-match the corpus, never exact-match a placeholder — the repo name is
  #    dynamic (the bundle command uses the same shape-match).
  corpus = first(c for c in hallouminate.list_corpora()
                 if c.startswith("repo:") and c.endswith(":wiki"))   # dynamic; their repo, not ours
  if corpus:
    return ("hallouminate", corpus)        # searchable, cross-session
  # 2. Fall back to a tracked file path everywhere else.
  return ("file", "docs/adr/<slug>-NNN.md")  # tracked in the consumer's repo
```

- **hallouminate present:** write each ADR into the consumer's
  `repo:<their-repo>:wiki` corpus via `add_markdown`. The corpus is shape-matched
  from `list_corpora`, never a literal — that is the portability invariant.
- **hallouminate absent:** write `docs/adr/<slug>-NNN.md` (tracked), emit a **loud
  one-line note** that the ADR went to a file rather than the wiki (never a silent
  degrade — see `curdle.md` § Atomic write), and recommend installing hallouminate
  so future rationale becomes searchable.
- **probe shape varies by harness** `[?]`: if `list_corpora` is unreachable, fall
  back to the tracked file path and say so — never block curdle on the probe.

The spec path follows the separate artifact resolver contract and remains in its
durable project corpus; ADR target resolution does not make the approved spec
transient.

## ADR format

Mirror the spec's own `## ADRs` section shape (this very spec uses it):

```markdown
### ADR-NNN: <one-line decision title>  [status: accepted]
- **Context:** <what made this a real decision; the forces in play>
- **Decision:** <what we chose>
- **Alternatives:** <the rejected options and why>
- **Consequences:** <what this buys and what it costs later>
```

Numbering is per-slug (`<slug>-001`, `-002`, …) on the file fallback; in the wiki,
prefix the page slug the same way so the series stays grouped.

## Timing

ADRs are a phase-one Curdle by-product. Write them **after** both handshake keys
pass, in the same local atomic step as the durable spec and before any external
follow-up publication. They never substitute for the spec's own `## Decisions`
table: the ADR is the long form; the choices-table row is the index entry.
