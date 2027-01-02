# Fork questions

A consequential fork question must let the user decide without a reread of the session.
The user must see why the fork comes next, what it decides, how each branch behaves, and what each branch costs.
This reference owns the shape of a Mold fork question.
The transport at [`../../cheese/references/ask-user-question.md`](../../cheese/references/ask-user-question.md) owns the delivery.

## Fork card

Show a fork card in visible prose immediately before every consequential question.
The card is the context that the transport's self-containment rule requires.

| Field | Content |
| --- | --- |
| `Basis:` | One lead-in sentence: "Based on X and Y, the next question is ...". X and Y are ledger ids with their findings. See [Basis](#basis). |
| `F-n` title | The decision as one question, in the user's terms. |
| `Decides:` | One sentence: the behavior or contract that changes with the choice. |
| `Moves:` | The acceptance criterion, public seam, or non-goal that the fork moves (the altitude tag). |
| `Today:` | One line or one graph of the current behavior, or `new` for new behavior. Add the recorded number that shows the size of the problem. |
| Branches | One row or one graph per option, with its gains, costs, and risks. |
| `Example:` | One concrete input with real values, and the result that the user sees in each branch. |
| `Legend:` | The symbols that the card uses. |

Take each number from the repository, the ledger, or the user, and name its source.
When nobody measured it, write `not measured`. Never invent a number. Mark an example value that you made up as `made up`.

Use this symbol set. Use one meaning for each symbol.

| Symbol | Meaning |
| --- | --- |
| `✔` | gain |
| `✘` | cost |
| `⚠` | risk |
| `?` | unverified claim (the `[?]` marker) |
| `──▶` | data or control flow |
| `──✗` | failure or lost data |

Draw the branches as a plain-text graph in a `text` fence when the fork changes flow, ownership, or order.
Use a symbol table when the branches differ only in properties.
Use Mermaid only when the host renders it. A terminal does not.
Keep each graph to eight lines or fewer.
For an architecture fork, name the C4 level and the elements in the graph, as [`diagrams.md`](../../cheese/references/diagrams.md) defines them.

Example:

```text
Basis:   Based on ev-2 (workers crash about once a week, certain) and F-1 (jobs stay
         in Postgres), the next question is where the retry count lives.
F-3  Where does the retry count live?
Decides: whether a job keeps its retry count after a worker crash.
Moves:   AC-2 (retries survive restart), seam `JobStore`
Today:   job ──▶ worker ──✗ crash ──▶ count lost   (6 crashes in 6 weeks, ev-2)

A  job ──▶ worker ──▶ [jobs.attempts]   ✔ survives crash   ✘ one migration
B  job ──▶ worker ──▶ (memory map)      ✔ no schema change ✘ lost on crash
C  job ──▶ broker header: attempts      ✔ no DB write      ⚠ couples to broker ?
D  Do Nothing                          ✔ zero work        ✘ AC-2 fails

Example: job 42 (made up) may try 3 times. It fails twice, then the worker crashes.
         A, C: one try left.  B, D: the count restarts, so it tries 3 more times.

Legend: ✔ gain  ✘ cost  ⚠ risk  ? unverified  ──▶ flow  ──✗ loss
```

Each option description in the question widget repeats that option's `✔`/`✘` line in words.
The widget can truncate the card. The option text must still stand alone.

Before you ask, check the question against these terse-question tests:

- The user can answer without a reread of an earlier turn.
- The basis tells the user why this fork comes next.
- Each option states an observable result, not only a label or a mechanism name.
- The question defines every project term that the user did not introduce.
- The card names the evidence and its confidence for each `⚠` and `?` claim.
- The example shows how the options differ. When the user would see the same result in each one, follow a case that shows the difference in security, risk, or later cost.

An example with equal results never makes a fork `[AGENT-DECIDED]`. Only [the choice scale](../../cheese/references/leverage-scale.md) decides who takes the choice.

If a test fails, expand the card before you ask.

## Basis

The basis leads the user from the evidence into the fork.
The visible prose before the question starts with the basis sentence.
The sentence cites the ledger entries that opened the fork ([`decision-ledger.md`](decision-ledger.md)):

- a settled fork whose answer exposed this fork, for example `F-1`;
- the evidence that changed the option set, for example `ev-2`;
- the goal clause or the acceptance line that the fork serves, for example `G-3` or `AC-2`.

Cite each item by its ledger id and its finding in a few words.
State the confidence of each cited item that is not `certain`.
Cite only settled forks. A fork whose basis needs an open fork waits for that fork; in the review canvas, list it in `depends_on`.

Each settled fork appears in the basis of each fork that it opens, so the forks read as one chain of reasons.
When no ledger entry opens a fork, the fork is not ready.
Ground it first with a Validate Cycle or an explorer digest, or demote it to `[AGENT-DECIDED]` or a follow-up candidate.
The `Asking` ledger line repeats the basis ids.

## Explain more

Every consequential fork question offers `Explain more` as an explicit choice.
Its description is "Show more context, an example, and the downstream effect before I choose."
When the options plus `Explain more` exceed the question primitive's capacity, use the transport's numbered fallback or lossless hybrid.
Never drop a design option to make space for `Explain more`.

Treat these replies as an `Explain more` selection:

- the user selects `Explain more`;
- the user replies `explain` or `explain <option>`;
- the reply says the question is unclear, too terse, or confusing, for example `wat` or `/wat`;
- the reply is a question about the fork instead of a choice.

Do not guess a choice from an unclear reply.

On an `Explain more` selection, the card did not work. Explain first, in a turn of its own:

1. Keep the same fork id. Do not open a new fork, and do not add another question to the turn.
2. Do not call the question tool in this turn. A picker covers the explanation, and the user sees only the question again.
   Make the explanation your final reply, so that it is the last text on the screen.
3. Write the explanation in this order, in plain words. Define each project term at its first use:
   1. what happens today, with one concrete case and its recorded numbers;
   2. what goes wrong, and for whom;
   3. the same case through each option to the result that the user sees. Use a table. Add a graph when the options change a flow, an owner, or an order (see [`diagrams.md`](../../cheese/references/diagrams.md));
   4. what each option makes easy or hard later;
   5. your recommendation and the one fact that would change it.
4. Only then repeat the fork: one line per option with the same letters, and "Reply with a letter, or name the part that is still unclear."

Rewording the question or the options is not an explanation.
When the user does not understand the problem itself, stop after the second item. Ask if that matches what they see, and hold the options until they confirm.
In the optional review canvas, put the explanation in the conversation and leave the fork card open.

Each re-explanation uses an angle that the user has not seen: another case, an everyday comparison, a larger graph, or the reason that the fork exists. Never repeat earlier text.
After a second unclear reply, ask for the easiest part of the fork first, or offer to take your recommendation if the user says so.
When the user selects `Explain more` for a specific option, explain only that option.
An explain round does not count toward the fork-round cap.
It adds no ledger decision.
