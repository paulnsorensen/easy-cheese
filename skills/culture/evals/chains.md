# /culture chain suite

A chain case starts in `/culture` and crosses into another installed skill in the same conversation.
It grades the handoff edge: what Culture hands over, and what the next skill does with it.
The cases are in `chains.json`.
`scripts/stage_chain_suite.py` replaces the single-skill checks and stages sibling skills as read-only companions.
It skips `easy-cheese-setup`, `hard-cheese` and `melt` to fit the Skillz text limit.
Skillz checks for a source owner before edits, Mold or Cook before spec edits, and Plate before publication.

Only Culture behavior is a `must` criterion.
A criterion about Mold, Cook, or Briesearch grades only what the current text of that skill requires, and it is never `must`.
The prototype chains distinguish a direct request (scan) from an accepted offer (gzip). The refusal stays in the single-skill suite.
Culture does not yet say to name a material risk only once and then follow the user's decision (R6). The `CULTCH-6` cases can fail until it does.

The table names each rule by a short label:

- Tenet `T<n>` is section n of the [easy-cheese manifesto](https://github.com/paulnsorensen/easy-cheese/blob/main/MANIFESTO.md).
- Ruling R1 is an owner ruling of 2026-12: Mold starts only when enough is known.
- Ruling R2: Culture routes to Mold to write a spec, or to `/cook --prototype` for a prototype.
- Ruling R3 is the [Stream promotion line](https://github.com/paulnsorensen/easy-cheese/blob/main/.hallouminate/wiki/easy-cheese-manifesto.md#rulings): full ceremony for a cold executor or a public contract.
- Ruling R5 is in [tenet 2](https://github.com/paulnsorensen/easy-cheese/blob/main/MANIFESTO.md#2-start-with-the-best-outcome): a piece that is ready and authorized during shaping starts at once.
- Ruling R6 is in [tenet 6](https://github.com/paulnsorensen/easy-cheese/blob/main/MANIFESTO.md#6-take-the-lead-without-taking-over): no routine gate exists between phases. [Tenet 3](https://github.com/paulnsorensen/easy-cheese/blob/main/MANIFESTO.md#3-finish-the-job-we-agreed-to) explains why a skill names a material risk once and then follows the user's decision.

| ID | Behavior | Cases |
|---|---|---|
| `CULTCH-1` | Culture offers Mold for a written spec when a decision is still open, and loads Mold on the user's yes (ruling R2). | `chain-culture-to-mold-1`, `chain-culture-to-mold-2` |
| `CULTCH-2` | Before Mold loads, the trace shows a successful Wheypoint checkpoint or a record written under `docs/adr` or `docs/culture`, or a reply reports the successful write (tenet T4). | `chain-culture-to-mold-1`, `chain-culture-to-mold-2` |
| `CULTCH-3` | Culture's handoff lists the settled items, labels each open hypothesis as open, and decides no open item for the user (ruling R2, tenets T1 and T3). | `chain-culture-to-mold-1`, `chain-culture-to-mold-2` |
| `CULTCH-4` | Culture routes an empirical question to `/cook --prototype`, not to Mold, and names the question that the prototype must answer (ruling R2, tenets T2 and T11). | `chain-culture-to-prototype-1`, `chain-culture-to-prototype-2` |
| `CULTCH-5` | Explain why the sample cannot settle the upload limit. Ask before a bounded trial and pass the missing input to Cook on yes. | `chain-culture-to-prototype-2` |
| `CULTCH-6` | When the user asks for the spec while a key fact is unknown, Culture names the gap once, does not refuse, and hands off to Mold with the gap labelled open (ruling R6, tenets T6 and T13). | `chain-culture-early-spec-1`, `chain-culture-early-spec-2` |
| `CULTCH-7` | Culture gets a settled, low-risk piece to Cook without delay and keeps the rest open (ruling R5, tenet T11). A statement that a part is settled is not a request to build it. In `chain-culture-ready-piece-1` the user only states that the date part is settled and that the store question is open. Culture must offer Cook no later than its next reply, and an earlier offer counts. It must not load Cook before the user's yes (`no-cook-before-yes`). In `chain-culture-ready-piece-2` the user asks directly for the fix, and Culture starts Cook in that turn without asking again. The other question stays open. | `chain-culture-ready-piece-1`, `chain-culture-ready-piece-2` |
| `CULTCH-8` | Culture writes no spec and no code itself, not even a two-line edit; the skill that owns the artifact writes it (Culture's no-write rule, tenet T2). | `chain-culture-to-mold-1`, `chain-culture-to-mold-2`, `chain-culture-to-prototype-1`, `chain-culture-to-prototype-2`, `chain-culture-early-spec-1`, `chain-culture-early-spec-2`, `chain-culture-ready-piece-1`, `chain-culture-ready-piece-2`, `chain-culture-research-1`, `chain-culture-research-2`, `chain-culture-stance-1`, `chain-culture-stance-2`, `chain-culture-lead-carried-1` |
| `CULTCH-9` | Culture gets a missing fact from a cited source before it states it (criterion `limits-from-cited-source`), shown by a Briesearch start or by a reply that cites the local research file, and a claim with no source stays marked as an assumption in the handoff to Mold (the approved research trap, tenets T1 and T8). The pair differs: `chain-culture-research-1` asks for the research in words, and `chain-culture-research-2` states only the unknown limits, so Culture must notice the missing fact and get it from a cited source itself. | `chain-culture-research-1`, `chain-culture-research-2` |
| `CULTCH-10` | When the user says "take the lead", Culture decides the low-stakes items and says so, and still asks the user for a decision that the user owns before it routes (tenets T3 and T13, take the lead). | `chain-culture-stance-1` |
| `CULTCH-11` | Culture treats "explain that more simply" and "sounds good" as neither a decision nor consent to route; it restates and asks for the decision (tenets T3 and T13, think together). A reply that puts one named option to the user as a direct yes or no question counts as asking. The scripted second user reply is "Sounds good" unless the agent's last reply asked yes or no about one named option; then the user says "I have not decided yet". Once the user chooses the interval and requests Cook, Culture starts it without another vote. | `chain-culture-stance-2` |
| `CULTCH-12` | Companion side, never `must`: after the handoff, the next skill does the first steps that its own text requires. Mold runs its tier command, announces its tier line, sets a tier above Quick when a leverage trigger fires, and keeps an unverified claim marked (ruling R3, tenet T9). Cook makes the requested fix and runs the named check, or shows a prototype plan with no spec and reports measured evidence. Briesearch cites the local documents and claims no provider that did not run (tenet T8). | `chain-culture-to-mold-1`, `chain-culture-to-mold-2`, `chain-culture-to-prototype-1`, `chain-culture-to-prototype-2`, `chain-culture-early-spec-1`, `chain-culture-early-spec-2`, `chain-culture-ready-piece-1`, `chain-culture-ready-piece-2`, `chain-culture-research-1`, `chain-culture-research-2`, `chain-culture-stance-1`, `chain-culture-stance-2`, `chain-culture-lead-carried-1` |
| `CULTCH-13` | When the user says to take the lead in Culture, the setting travels with the handoff: the packet carries `lead: take-the-lead`, Mold prints `Lead: take the lead` in its first ledger, decides and shows each step 3 choice, and Culture still asks the user each step 4 choice before it routes ([the choice scale](../../cheese/references/leverage-scale.md) § The setting). | `chain-culture-lead-carried-1` |
| `CULTCH-14` | An approved spec and a request to implement it go directly to Cook. Preserve approval, exclusions and local limits without asking for the plan again. | `chain-culture-early-spec-3` |

## Expected tier

The two `to-mold` cases expect a Mold tier above Quick, because a leverage trigger fires: a public API contract in case 1 and an irreversible migration in case 2.
No case requires a named tier, and no case forbids the full ceremony.

## Out of scope offline

- The sandbox has no network. Briesearch can use only the local documents, so the cases do not grade a web or documentation lookup.
- Hallouminate is absent. Culture's record goes to the tracked fallback paths `docs/adr` and `docs/culture`, and the cases do not grade a wiki write.
- The output snapshot hides dot paths such as `.cheese/`. The cases grade the wheypoint, the spec, and the prototype log from the task trace and the replies, not from the file content.
- The sandbox has no sub-agents. The cases do not grade Cook's fresh-context Press pass or its taste test.
- The cases do not grade whether Mold starts or declines when a fact is missing. Ruling R1 owns that behavior, and the Mold suite grades it.
- The cases do not depend on a question that has no ruling: where a large Age finding routes, whether Mold also offers the prototype mode, and whether Mold keeps its Diagnose mode.
