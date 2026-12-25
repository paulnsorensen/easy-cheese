# The choice scale: who decides a design choice

Mold and Culture read this file to decide, for each design choice, who takes it.
Age, Cook, and Cheese do not apply the scale.
The leverage triggers in [`routing-policy.md`](routing-policy.md) § Leverage triggers and their use for routing do not change.

## The four steps

| Step | Name | What the agent does |
| --- | --- | --- |
| 4 | always a question | Asks the user. No setting changes this. |
| 3 | a question | Asks the user. While the user has said to take the lead, decides and shows it. |
| 2 | decide and show | Decides, logs it, and shows it to the user again after the spec is saved. |
| 1 | decide and record | Decides and records it in the spec's choices table. Nothing shows it again. |

A high-leverage choice always goes to the user.
A "consequential fork" is a choice that is a question at the setting in force: step 4, or step 3 while the setting is `ask`.
Every other choice is `[AGENT-DECIDED]` with a vetoable alternative.

## Step table

A choice starts at step 1. Add the effect of each fact. The step never goes below 1 or above 4.

| Fact | Value | Effect |
| --- | --- | --- |
| start | any choice | step 1 |
| location | `class` | +0 |
| location | `module` | +1 |
| location | `cross-module` | +1 |
| location | `contract` | +2 |
| later cost | `contained` | +0 |
| later cost | `spreading` | +0 |
| later cost | `structural` | +1 |
| precedent | a citation | -1 |
| trigger | a fired leverage trigger | step 4 |
| kind | `scope` | step 4 |
| kind | `grand-plan` | step 4 |
| kind | `delivery-plan` | step 2 |

A fired trigger, `scope`, and `grand-plan` set step 4, and a precedent does not lower them.
`delivery-plan` sets step 2 and ignores the location, the later cost, and a precedent.

## Action table

| Step | Setting `ask` | Setting `take-the-lead` |
| --- | --- | --- |
| 4 | ask | ask |
| 3 | ask | show |
| 2 | show | show |
| 1 | record | record |

## The facts

- **Location** — where the choice sits in the code, not what kind of code it is. Use the tiers of [`../../age/references/dimensions.md`](../../age/references/dimensions.md) § Location classification: `class`, `module`, `cross-module`, `contract`. A published surface is `contract`: an exported symbol, a CLI command or flag, `argv` or stdin, a configuration key, a wire or file format, a schema, or an enum value.
- **Later cost** — how the cost of a later change grows: `contained`, `spreading`, or `structural`, as in [`../../age/references/dimensions.md`](../../age/references/dimensions.md) § Fix-cost-later.
- **Precedent** — a convention in the repository or the user's own words that already decides the choice. Cite it as `path:line` or quote the user. A precedent lowers the step by one, not below step 1. A guess is not a precedent.
- **Blast radius and confidence** — state them beside each choice. They do not move the step.

When two locations or two later costs fit, choose the higher one.

## Kinds of choice

- **code** — a choice in the code. The step table computes its step from the facts.
- **scope** — a choice that adds or cuts scope. Always step 4.
- **grand plan** — a plan choice that moves a goal clause, an acceptance criterion, or a non-goal. Always step 4.
- **delivery plan** — a plan choice that moves only order, grouping, or pull request shape. A Cook plan is a delivery plan. Step 2: the agent decides it and shows it.

When the user says that plans are the user's to decide, the agent asks the user for each delivery plan and each Cook plan, until the user says otherwise.

## The setting

The setting has two values: `ask` and `take-the-lead`. The default is `ask`.

- When the user says to take the lead, the setting becomes `take-the-lead`: the agent decides and shows each step-3 choice. Step 4 stays a question.
- The setting holds from round to round, for the rest of the session, until the user changes it.
- When the user says to ask again, the setting returns to `ask`.
- When the user hands over one named choice ("you pick the name"), the agent decides that choice only. The setting does not change.
- When the user asks for less detail ("keep it short"), the setting does not change.
- The ledger prints the setting in force each round: `Lead: ask`, or `Lead: take the lead` with the user's words.
- One skill hands the setting to the next in the same session through the `lead` key of `handoff_context`: `lead: ask | take-the-lead`. An absent key means `ask`. A new session starts at `ask`.

## Compute the step

Mold computes each step with its `choice-step` command. Mold's [decision ledger](../../mold/references/decision-ledger.md) shows the call.
The command prints the step, the action, the reasons, and one line. The action is `ask`, `show`, or `record`.
Culture has no archive. Culture works the two tables above by hand.

## Where each choice goes

| Action | Ledger | Spec |
| --- | --- | --- |
| ask | `Asking`, then `Decided` when the user answers | a row in the choices table with an `F-n` id |
| show | `[AGENT-DECIDED]` | a row with an `AD-n` id; Mold prints it again after the save |
| record | `[AGENT-DECIDED]` | a row with an `AD-n` id |
