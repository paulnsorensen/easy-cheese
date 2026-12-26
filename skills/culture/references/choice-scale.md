# Culture and the choice scale

Culture uses the same scale as Mold: [the choice scale](../../cheese/references/leverage-scale.md).
Culture has no archive command, so it works the step table and the action table by hand.
Internal mode does the same and hands the result back to its caller.

## Which choices are questions

- Compute the step of each choice from its facts. The scale defines the facts and the two tables.
- A consequential fork is a choice that is a question at the setting in force. Ask it, one at a time, in the dialogue.
- Every other choice is `[AGENT-DECIDED]` with a vetoable alternative. A step 2 choice is shown again before the session ends. A step 1 choice is only recorded.

## The ledger

The `Ideas / Decisions / Info` ledger (`../SKILL.md` § Record ledger) holds one more line each round: the `Lead:` line, `Lead: ask` or `Lead: take the lead ("<the user's words>")`.
Culture prints each agent choice with its step: `AD-n [step n]: <choice> · veto: <alternative>`.

## The setting

The rules for when the setting holds and when it changes are in [the choice scale](../../cheese/references/leverage-scale.md) § The setting. Culture applies them as written.

## The handoff packet

Culture puts `lead` in every handoff packet: `lead: ask | take-the-lead`.
When Culture starts from a packet, it reads `lead` from it. An absent key means `ask`.
A new session starts at `ask` ([`../../cheese/references/handoff-gate.md`](../../cheese/references/handoff-gate.md) § Context payloads).
