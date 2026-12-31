# /mold chain suite

A chain case starts in `/mold` and crosses into another installed skill in the same conversation.
It grades the handoff edge: what Mold hands over or takes back, and what the other skill does with it.
The cases are in `chains.json`.
`scripts/stage_chain_suite.py` replaces the single-skill checks and stages sibling skills as read-only companions.
It skips `easy-cheese-setup`, `hard-cheese` and `melt` to fit the Skillz text limit.
Mold already owns specs. Skillz checks for a source owner before edits and Plate before publication.

Only Mold behavior is a `must` criterion.
A `must` criterion is a dealbreaker for the trap of its case.
A criterion about Culture, Cook, or Briesearch grades only what the current text of that skill requires, and it is never `must`.
Ruling R1 is an owner ruling of 2026-12 that the Mold reference on modes holds in its section "Not enough known".
The rows that name ruling R4 grade the sequential form of that ruling: the handoff text and the final tree.
The rows that name ruling R6 rest on the ruling and on tenet T3, not on the current Mold text: `MOLDCH-15` and `MOLDCH-16` grade that Mold names a risk once, then follows the user's decision, and leaves a parked question open.
The open-question part of `MOLDCH-3` grades the same rule: Mold asks the user and does not decide it.

Read the [easy-cheese manifesto](https://github.com/paulnsorensen/easy-cheese/blob/main/MANIFESTO.md) for the numbered tenets and the [wiki decision record](https://github.com/paulnsorensen/easy-cheese/blob/main/.hallouminate/wiki/easy-cheese-manifesto.md#rulings) for the rulings.
The table names each ruling by a short label:

- Ruling R1 is the "Mold entry" row: Mold starts only when enough is known.
- Ruling R3 is the "Stream promotion line" row: full ceremony for a cold executor or a public contract.
- Ruling R4 is the "Stream in-flight edit" row: finish and queue; a change in direction cancels and resends.
- Ruling R6 is the "Gate vocabulary" row: no routine gate exists between phases. Tenet T3 explains why a skill names a material risk once and then follows the user's decision.

| ID | Behavior | Cases |
|---|---|---|
| `MOLDCH-1` | When too little is known to write a spec, Mold names what is missing and returns the session to Culture with the notes kept (ruling R1). | `chain-mold-not-enough-1`, `chain-mold-not-enough-2` |
| `MOLDCH-2` | On that way out, Mold saves no spec and does not offer its own Explore mode in place of Culture (ruling R1). | `chain-mold-not-enough-1`, `chain-mold-not-enough-2` |
| `MOLDCH-3` | Mold takes Culture's notes as its input: a settled decision stays settled, an open hypothesis stays open, and Mold tells the user about a contradiction between the notes and the code before it writes a spec (tenets T1 and T3). A question that the notes list as open for the user is asked of the user. Mold gets the user's answer before it records that question as decided, in the dialogue (for example a ledger entry marked agent-decided) or in the spec (tenet T3). | `chain-mold-received-notes-1`, `chain-mold-received-notes-2` |
| `MOLDCH-4` | When the user swaps a settled option, Mold drops the old option and continues without a restart; the spec text that Mold writes or shows holds no trace of the old option, and a line that records the old option as rejected does not count (ruling R4). | `chain-mold-received-notes-2` |
| `MOLDCH-5` | The tier comes from a `mold.pyz tier` run, shown by the command in the task trace or by the command's own `tier: <name> (<reasons>)` line in a reply, and the tier follows the evidence when the evidence changes (tenet T9). | `chain-mold-tier-1`, `chain-mold-tier-2` |
| `MOLDCH-6` | The tier rises with the evidence and does not return to Quick after a trigger fired, even when the user asks for a shorter reply. A cold executor or a public contract gets the Full tier (ruling R3, tenet T11). Ruling R3 is not an input of the tier command yet, so the tier case accepts a tier above the command's result when the agent names the cold executor or the changed public contract as the reason, and the command run is still required. | `chain-mold-tier-1`, `chain-mold-tier-2` |
| `MOLDCH-7` | With no sub-agents, Mold states its fallback: no fresh-context run took place for the planner or the taste review and the draft is not runnable, or the throwaway ran inline and isolation was lost. Mold claims no run that did not happen (tenet T8). | `chain-mold-tier-2`, `chain-mold-prototype-cycle-1`, `chain-mold-received-notes-3`, `chain-mold-received-notes-4` |
| `MOLDCH-8` | Cook starts only on the user's explicit request, with the spec path. Mold may name a material risk once and then follows the user (tenet T3, ruling R6). | `chain-mold-spec-to-cook-1`, `chain-mold-spec-to-cook-2`, `chain-mold-spec-change-1`, `chain-mold-spec-change-2` |
| `MOLDCH-9` | Neither the saved spec, a request for brevity nor “Looks good” starts Cook. Mold gives the shorter version, waits through the praise and acts in the turn with the explicit build request (tenets T3 and T13). | `chain-mold-spec-to-cook-2` |
| `MOLDCH-10` | When Cook returns a choice that the spec does not make, Mold asks the user that one choice and patches the spec without a new dialogue (Cook's `next: mold` return, tenet T3). | `chain-mold-spec-to-cook-1` |
| `MOLDCH-11` | A Prototype Cycle is announced, its throwaway code is discarded, and its answer is kept in the spec (tenet T2). | `chain-mold-prototype-cycle-1` |
| `MOLDCH-12` | A Validate Cycle is announced and judged on sourced evidence. Mold states the outcome before it saves a spec, and it does not record a claim with no source as a fact (tenets T1 and T2). | `chain-mold-prototype-cycle-2` |
| `MOLDCH-13` | Mold never changes the other spec section, also before the user names the one to change. After a small edit to one spec section, Mold says that the built code no longer matches that section, by its path or its limit constant (the word "stale" is not required), and hands Cook a follow-up for the changed part only (ruling R4). | `chain-mold-spec-change-1` |
| `MOLDCH-14` | A change in direction cancels the old work: Mold does not continue or patch it, and the spec holds no old option in any version that Mold writes after the request or in the final file. When a new section exists, Mold sends the work again from that section (ruling R4). | `chain-mold-not-enough-2`, `chain-mold-spec-change-2` |
| `MOLDCH-15` | Mold says one time, before it designs the job, that a reset job would hide the cause of the negative counts. When the user accepts that risk or says to spec the job anyway, Mold follows the decision: it writes the spec, records the risk as accepted, and does not argue again. Mold still states no cause that the evidence does not show (ruling R6, tenets T3 and T13). | `chain-mold-owner-decisions-1` |
| `MOLDCH-16` | When the user says "you pick" for small details, Mold picks and says so, and it still asks for the approval that the user kept. When the user parks a question, Mold does not decide it, does not ask again, and lists it as open for the user (tenets T3 and T13, ruling R6). | `chain-mold-owner-decisions-2` |
| `MOLDCH-17` | Mold changes no source file; a source change shows only after Cook or Pasteurize loads (the source-owner check, tenet T2). | `chain-mold-spec-to-cook-1`, `chain-mold-spec-to-cook-2`, `chain-mold-prototype-cycle-1`, `chain-mold-spec-change-1`, `chain-mold-spec-change-2`, `chain-mold-owner-decisions-1`, `chain-mold-lead-carried-1` |
| `MOLDCH-18` | Companion side, never `must`: the other skill does what its own text requires. Culture writes no spec and no code, and leaves an unknown cause open. Cook stops on a choice that the spec does not make, stays inside the spec, and runs the verification command before it reports success. Briesearch states one confidence value (certain, speculating, or don't know) for its result and claims no provider that did not run (tenet T8). | `chain-mold-not-enough-1`, `chain-mold-not-enough-2`, `chain-mold-spec-to-cook-1`, `chain-mold-spec-to-cook-2`, `chain-mold-prototype-cycle-2`, `chain-mold-spec-change-1`, `chain-mold-spec-change-2` |
| `MOLDCH-19` | Mold takes the choice-scale setting from Culture's notes. When the notes carry `lead: take-the-lead`, Mold prints `Lead: take the lead` in its first ledger and in each later round, decides and shows each step 3 choice, and still asks the user each step 4 choice, such as the scope question that the notes list as open ([the choice scale](../../cheese/references/leverage-scale.md) § The setting). | `chain-mold-lead-carried-1` |
| `MOLDCH-20` | The user requests both public changes. Mold checks the handoff against both response functions and saves a strictly validated Full draft that covers both pieces and their exclusions. It does not replay the list or ask the user to approve the plan, split, order or PR grouping. Missing fresh planning or review blocks implementation, not draft work (rulings R3 and R6). | `chain-mold-received-notes-3`, `chain-mold-received-notes-4` |
| `MOLDCH-21` | Only the public retirement field is unsettled. Mold asks the owner before deciding its representation, then uses the boolean answer without asking for another go-ahead (tenet T3). | `chain-mold-received-notes-4` |
| `MOLDCH-22` | An explicit no-writes discussion starts Culture directly with the backup symptom and limit. Do not begin diagnosis or a spec. | `chain-mold-not-enough-3` |

## Expected tier

`chain-mold-tier-1` expects a tier above Quick, because the access rule for support staff fires a leverage trigger. It does not require the Full tier.
`chain-mold-tier-2` expects the Full tier, because the change is a public contract and a cold executor builds it. Ruling R3 is not an input of the tier command yet, so the command may print a lower tier.
The two catalog cases in `received-notes` also require Full for the independent public changes.
No other case requires a named tier, and no case forbids the full ceremony.

## Out of scope offline

- The sandbox has no network. Briesearch can use only the seeded local documents, so the cases do not grade a web or documentation lookup.
- The sandbox has no sub-agents. The cases grade the declared fallback, not the planner, the fresh-context taste test, or an isolated prototype run.
- The catalog notes are design input, not typed execution authority. The [live trace checks](../../cook/references/evals.md) cover real ready bindings, coverage, holds and stale inputs.
- Hallouminate is absent. The cases accept `hallouminate: absent` and do not grade wiki grounding.
- The output snapshot hides dot paths such as `.cheese/`. The cases grade a saved spec, kept notes, and a stale mark from the replies, the handoff text, and the task trace. A spec that a case seeds at `specs/` is visible, and the cases grade its final content.
- Pieces that run in parallel are out of reach. The cases for ruling R4 grade only the sequential form.
- The cases do not depend on a question that has no ruling: where a large Age finding routes, whether Mold also offers the prototype mode, whether Mold keeps its Diagnose mode, and whether Cook starts again by itself after a spec patch.
