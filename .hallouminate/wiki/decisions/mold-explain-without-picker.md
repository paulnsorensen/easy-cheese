# Mold explain without picker

After an unclear reply to a fork, Mold explains in a turn that opens no question picker. The options come back as text at the end of that explanation.[^rule] Before this rule, Mold wrote the explanation and opened the same picker on top of it, so the user saw only the question again.

## Evidence

In past sessions, five picker answers from December 2026 asked for an explanation ("Explain more", "explain ...", or "/wat"). Not all of them were Mold forks. In all five, the next question picker opened 25 to 63 seconds after the answer. In four, the agent sent the explanation as a separate message and then opened the picker in the same turn. In the three that were read in full, the gap was 6 to 10 seconds. In the fifth, it sent no explanation message.[^sessions]

A small comparison on 2027-01-02 used the same request and the reply "wat?" in a chat with a text picker, a fenced `picker` block. There was one dialogue for each version:

| Skill text | Reply to "wat?" |
| --- | --- |
| Before the change (`57b0125d`) | Plain explanation, then the same picker again |
| After the change | What happens today, a graph, one order through each option, and the options as text. No picker |

Without a picker, the old text already explained its forks in both dialogues. So a case with no picker cannot find this failure. That is why `mold-explain-1` gives the chat a text picker and has a required `no-picker-on-explanation` criterion.

### Blind grading of the criteria

Two graders scored the four dialogues without knowing the version. They gave the same level on all 32 grades. They also named the same loose wording, so the criteria were tightened and a third grader scored them again:

| Case | Old text | New text |
| --- | --- | --- |
| `mold-explain-1` | Fails the required `no-picker-on-explanation` (level 1). `example-through-each-option` and `explanation-draws-path` are at level 1 | Passes every required criterion. `plain-words` is at level 3, all others at 4 |
| `mold-explain-2` | Fails the required `explains-not-reasks` (level 1). `card-example` is at level 1 | Every criterion at level 4 |

The third grader found that a worked example of today's behavior could be read as the do-nothing option. The required criterion now says that such an example is part of the explanation. That last edit was not graded again.

## Fork card data

A fork card also has an `Example:` line: one concrete input through every branch. `Today:` holds the recorded number that shows the size of the problem. The agent names the source of each number, writes `not measured` when nobody measured it, and marks made-up example values.

## Limits

- This is one dialogue for each version of each case. It is not a Skillz run, and no suite baseline exists for the `explain` family.
- The dialogues stop before a spec is saved. They used an earlier `docs/WEBHOOKS.md` with smaller numbers, which did not fit the stated deploy rate.
- The text picker stands in for a real host picker. Check a real transcript for the host behavior.

[^rule]: `skills/mold/references/fork-questions.md` § Explain more; `skills/cheese/references/ask-user-question.md` § Semantic question record.
[^sessions]: Session log query over question-picker results, 2027-01-02.

_Source: branch `t3/mold-explain-eval`; `skills/mold/evals/journeys.json` (`mold-explain-1`, `mold-explain-2`) · Updated: 2027-01-02._
